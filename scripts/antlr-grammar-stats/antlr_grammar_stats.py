# /// script
# requires-python = ">=3.12"
# dependencies = ["antlr4-python3-runtime==4.13.2", "antlr4-tools>=0.2.2"]
# ///
"""Counts the rules of an ANTLR4 grammar unit with a listener on the ANTLRv4 grammar of antlr/grammars-v4."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import urlopen

ANTLR_VERSION = "4.13.2"  # keep in sync with the runtime pinned above
# Pinned, so that the counts do not change when grammars-v4 does. To update, change the commit.
GRAMMARS_V4_COMMIT = "66cf58a009bfb7cf5c4d55f46c7beb7783ed12d0"
BASE_URL = f"https://raw.githubusercontent.com/antlr/grammars-v4/{GRAMMARS_V4_COMMIT}/antlr/antlr4/"
GRAMMAR_FILES = ("ANTLRv4Lexer.g4", "ANTLRv4Parser.g4")
SUPPORT_FILE = "Python3/LexerAdaptor.py"
# one directory per commit and ANTLR version; ignored by git through the `**_generated` pattern
PARSER_DIR = Path(__file__).resolve().parent / "_generated" / f"{GRAMMARS_V4_COMMIT[:12]}-{ANTLR_VERSION}"

KINDS = ("parser", "lexer")  # fragments are no tokens of their own and are not counted
# the lexer rules with one of these commands; their names are listed in addition to their kind
HIDING_COMMANDS = ("skip", "channel(HIDDEN)")
HIDDEN = "skipped_or_hidden"


def build_parser() -> None:
    """Downloads the ANTLRv4 grammar and generates its Python parser, once (needs network and Java)."""
    if PARSER_DIR.exists():
        return
    print(f"Generating the ANTLRv4 parser from grammars-v4 {GRAMMARS_V4_COMMIT[:12]} ...", file=sys.stderr)
    PARSER_DIR.parent.mkdir(exist_ok=True)
    # built next to the target and renamed when complete, so that a failed run leaves no half-built parser
    with tempfile.TemporaryDirectory(dir=PARSER_DIR.parent) as tmp:
        build = Path(tmp) / "build"
        build.mkdir()
        for name in (*GRAMMAR_FILES, SUPPORT_FILE):
            with urlopen(BASE_URL + name, timeout=60) as response:
                source = response.read().decode("utf-8")
            if name.endswith(".g4"):
                source = source.replace("this.", "self.")  # what grammars-v4's Python3/transformGrammar.py does
            (build / Path(name).name).write_text(source, encoding="utf-8")
        antlr4 = shutil.which("antlr4")
        if antlr4 is None:
            sys.exit("antlr4 (from antlr4-tools) is not on PATH; start the script with `uv run`")
        subprocess.run(
            [antlr4, "-v", ANTLR_VERSION, "-Dlanguage=Python3", *GRAMMAR_FILES], cwd=build, check=True
        )
        build.rename(PARSER_DIR)


def count_rules(paths: list[Path]) -> tuple[dict[Path, dict[str, list[str]]], list[str]]:
    """The names of the rules each file defines, by kind, and the syntax errors found while reading the files."""
    build_parser()
    sys.path.insert(0, str(PARSER_DIR))
    from antlr4 import CommonTokenStream, FileStream, ParseTreeWalker
    from antlr4.error.ErrorListener import ErrorListener
    from ANTLRv4Lexer import ANTLRv4Lexer
    from ANTLRv4Parser import ANTLRv4Parser
    from ANTLRv4ParserListener import ANTLRv4ParserListener

    errors: list[str] = []

    class CollectErrors(ErrorListener):
        def __init__(self, path: Path):
            self.path = path

        def syntaxError(self, recognizer, symbol, line, column, message, exception):
            errors.append(f"{self.path}:{line}:{column} {message}")

    class RuleListener(ANTLRv4ParserListener):
        def __init__(self):
            self.rules: dict[str, list[str]] = {kind: [] for kind in (*KINDS, HIDDEN)}
            self.lexer_rule: str | None = None

        def enterParserRuleSpec(self, ctx):
            if ctx.RULE_REF() is not None:  # None if the parser recovered from a syntax error
                self.rules["parser"].append(ctx.RULE_REF().getText())

        def enterLexerRuleSpec(self, ctx):  # also called for the rules of every `mode`
            if ctx.TOKEN_REF() is not None and ctx.FRAGMENT() is None:
                self.lexer_rule = ctx.TOKEN_REF().getText()
                self.rules["lexer"].append(self.lexer_rule)

        def exitLexerRuleSpec(self, ctx):
            self.lexer_rule = None

        def enterLexerCommand(self, ctx):
            if self.lexer_rule is not None and ctx.getText() in HIDING_COMMANDS:
                if self.lexer_rule not in self.rules[HIDDEN]:
                    self.rules[HIDDEN].append(self.lexer_rule)

    per_file: dict[Path, dict[str, list[str]]] = {}
    for path in paths:
        lexer = ANTLRv4Lexer(FileStream(str(path), encoding="utf-8-sig"))
        parser = ANTLRv4Parser(CommonTokenStream(lexer))
        for recognizer in (lexer, parser):
            recognizer.removeErrorListeners()
            recognizer.addErrorListener(CollectErrors(path))
        listener = RuleListener()
        ParseTreeWalker.DEFAULT.walk(listener, parser.grammarSpec())
        per_file[path] = listener.rules
    return per_file, errors


def unit_rules(per_file: dict[Path, dict[str, list[str]]]) -> dict[str, list[str]]:
    """The rules of all files together; a name that several files define counts once."""
    return {
        kind: sorted({name for rules in per_file.values() for name in rules[kind]}) for kind in (*KINDS, HIDDEN)
    }


def counts(rules: dict[str, list[str]]) -> dict[str, int]:
    by_kind = {kind: len(rules[kind]) for kind in KINDS}
    return {**by_kind, "total": sum(by_kind.values())}


def grammar_files(inputs: list[Path]) -> list[Path]:
    """Every given file, and for every given directory the .g4 files directly in it."""
    files: list[Path] = []
    for path in inputs:
        if path.is_dir():
            found = sorted(path.glob("*.g4"))
            if not found:
                sys.exit(f"no .g4 files in {path}")
            files += found
        elif path.is_file():
            files.append(path)
        else:
            sys.exit(f"no such file or directory: {path}")
    return list(dict.fromkeys(files))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "grammars",
        nargs="*",
        type=Path,
        help=".g4 files, or directories with .g4 files; all of them together are one grammar unit",
    )
    parser.add_argument("--json", action="store_true", help="print JSON, including the rule names")
    parser.add_argument("--build-only", action="store_true", help="only generate the ANTLRv4 parser, if missing")
    args = parser.parse_args()
    if args.build_only:
        build_parser()
        return
    if not args.grammars:
        parser.error("no grammar files given")

    per_file, errors = count_rules(grammar_files(args.grammars))
    unit = unit_rules(per_file)

    if args.json:
        print(
            json.dumps(
                {
                    "grammars_v4_commit": GRAMMARS_V4_COMMIT,
                    "files": {str(path): counts(rules) for path, rules in per_file.items()},
                    "unit": {"counts": counts(unit), "rules": unit},
                    "syntax_errors": errors,
                },
                indent=2,
            )
        )
    else:
        rows = [(str(path), counts(rules)) for path, rules in per_file.items()] + [("unit", counts(unit))]
        width = max(len(name) for name, _ in rows)
        columns = (*KINDS, "total")
        print(f"{'file':<{width}}" + "".join(f"{column:>10}" for column in columns))
        for name, row in rows:
            print(f"{name:<{width}}" + "".join(f"{row[column]:>10}" for column in columns))
        for error in errors:
            print(f"syntax error: {error}", file=sys.stderr)

    if errors:  # rules may be missing, so the counts must not pass as complete
        sys.exit(1)


if __name__ == "__main__":
    main()
