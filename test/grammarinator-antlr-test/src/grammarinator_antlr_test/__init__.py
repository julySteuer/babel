"""Evaluate the ANTLR rule coverage of blackbox grammarinator across the antlr/grammars-v4 corpus and report an
overall and a per-grammar score.

The counterpart of nautilus-antlr-test: grammar discovery, start rule, score and report are imported from it, and
the inputs are traced by the antlr_coverage binary, which shares its antlr4-parse code with the nautilus runs."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from babel_antlr.antlr_ir_decoder import (
    _generate_acted_productions,
    _lexer_productions,
    _plain_separator,
)
from babel_antlr.encoder import _to_antlr_ir
from nautilus_antlr_test import (
    COMMENT_RE,
    DEFAULT_SEED_TIMEOUT,
    FUZZER_DIR,
    PARSER_RULE_RE,
    GrammarUnit,
    clean_grammar,
    clone_grammars_v4,
    discover_units,
    prune_non_grammar_files,
    report,
    resolve_start_rule,
    tool_failure,
    write_results_json,
)
from tqdm import tqdm

COVERAGE_BIN = FUZZER_DIR / "target" / "release" / "antlr_coverage"

# grammarinator's own default is unlimited, which on recursive grammars runs into huge outputs or a RecursionError.
# Where a rule cannot be finished within a limit, grammarinator raises the limit just far enough.
DEFAULT_MAX_DEPTH = 30
DEFAULT_MAX_TOKENS = 1000
DEFAULT_GENERATE_TIMEOUT = 600  # seconds to generate all inputs of one grammar

LEXER_GRAMMAR_RE = re.compile(r"(?m)^\s*lexer\s+grammar\b")

SEPARATORS = {" ": "space_serializer", "\n": "newline_serializer", "": "none_serializer"}
SERIALIZER_MODULE = """\
def space_serializer(root):
    return " ".join(root.tokens())


def newline_serializer(root):
    return "\\n".join(root.tokens())


def none_serializer(root):
    return "".join(root.tokens())
"""


def build_coverage_tool() -> None:
    subprocess.run(
        ["cargo", "build", "--release", "--bin", COVERAGE_BIN.name], cwd=FUZZER_DIR, check=True
    )


def token_separator(files: list[Path], whitespace: str = "auto") -> str:
    """What goes between two tokens: the same choice `babel-cli translate --whitespace` makes for nautilus."""
    if whitespace == "space":
        return " "
    if whitespace == "none":
        return ""
    acted: dict = {}
    lexer: dict = {}
    try:
        for f in files:
            ir = _to_antlr_ir(f.read_text(errors="ignore"))
            acted |= _generate_acted_productions(ir.action_blocks)
            lexer |= _lexer_productions(ir.production_rules)
        separator = _plain_separator("auto", acted, lexer)
    except Exception:  # noqa: BLE001 - babel's limits must not count against grammarinator
        return " "
    return separator.terminal if separator is not None else ""


def root_grammar_files(files: list[Path], start_rule: str) -> list[Path]:
    """The files to hand to grammarinator-process. It takes at most one lexer and one parser grammar and silently
    keeps the last of each, so two kinds of files are left out:
      - files another file of the unit `import`s (grammarinator resolves imports itself)
      - if the unit holds several grammars, the parser / combined grammars that do not define the start rule"""
    imported: set[str] = set()
    for f in files:
        source = COMMENT_RE.sub(
            lambda m: m.group(0) if m.group(0)[0] in "'[" else "", f.read_text(errors="ignore")
        )
        for line in source.splitlines():
            statement = line.strip()
            if statement.startswith("import ") and statement.endswith(";"):
                for name in statement[len("import ") : -1].split(","):
                    imported.add(name.split("=")[-1].strip())
    files = [f for f in files if f.stem not in imported]

    sources = {f: clean_grammar(f.read_text(errors="ignore")) for f in files}
    defining = {f for f in files if start_rule in {m.group(1) for m in PARSER_RULE_RE.finditer(sources[f])}}
    if not defining:
        return files
    return [f for f in files if f in defining or LEXER_GRAMMAR_RE.search(sources[f])]


def _last_line(text: str, fallback: str) -> str:
    lines = text.strip().splitlines()
    return lines[-1] if lines else fallback


def _run(step: str, command: list[str], timeout: int) -> str:
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, errors="replace", timeout=timeout, check=False
        )
    except subprocess.TimeoutExpired as err:
        raise RuntimeError(f"{step} timed out after {timeout}s") from err
    if result.returncode != 0:
        raise RuntimeError(f"{step} failed: {_last_line(result.stderr, 'non-zero exit status')}")
    return result.stdout


def _tool(name: str) -> str:
    """The grammarinator executable of the interpreter that runs this script."""
    return str(Path(sys.executable).parent / name)


def build_generator(unit: GrammarUnit, start_rule: str, gen_dir: Path, timeout: int) -> str:
    """Runs grammarinator-process and returns the reference of the generator class (`module.class`)."""
    gen_dir.mkdir(parents=True, exist_ok=True)
    _run(
        "grammarinator-process",
        [
            _tool("grammarinator-process"),
            *(str(f.resolve()) for f in root_grammar_files(unit.files, start_rule)),
            # actions, predicates and base classes are written for ANTLR's targets, not for the python generator
            "--no-actions",
            "-D",
            "superClass=Generator",
            "--rule",
            start_rule,
            "-o",
            str(gen_dir),
        ],
        timeout,
    )
    generators = sorted(gen_dir.glob("*Generator.py"))
    if len(generators) != 1:
        raise RuntimeError(
            f"grammarinator-process wrote {len(generators)} generators, expected exactly one"
        )
    (gen_dir / "babel_serializers.py").write_text(SERIALIZER_MODULE)
    return f"{generators[0].stem}.{generators[0].stem}"


def generate_inputs(
    generator: str,
    start_rule: str,
    gen_dir: Path,
    seeds_dir: Path,
    repetitions: int,
    separator: str,
    max_depth: int,
    max_tokens: int,
    random_seed: int | None,
    timeout: int,
) -> None:
    seeds_dir.mkdir(parents=True, exist_ok=True)
    command = [
        _tool("grammarinator-generate"),
        generator,
        "--sys-path",
        str(gen_dir),
        "-r",
        start_rule,
        "-s",
        f"babel_serializers.{SEPARATORS[separator]}",
        "-d",
        str(max_depth),
        "--max-tokens",
        str(max_tokens),
        "-n",
        str(repetitions),
        "-j",
        "1",  # grammars already run in parallel
        "--sys-recursion-limit",
        "10000",
        "--encoding-errors",
        "replace",
        "-o",
        str(seeds_dir / "seed_%d"),
    ]
    if random_seed is not None:
        command += ["--random-seed", str(random_seed)]
    _run("grammarinator-generate", command, timeout)


def measure_coverage(
    unit: GrammarUnit,
    start_rule: str,
    seeds_dir: Path,
    seed_timeout: int,
    timeout: int,
    histogram: Path | None = None,
) -> dict:
    command = [
        str(COVERAGE_BIN),
        "--seeds-dir",
        str(seeds_dir),
        "--start-rule",
        start_rule,
        "--antlr-timeout",
        str(seed_timeout),
        *(arg for f in unit.files for arg in ("--antlr", str(f))),
    ]
    if histogram is not None:
        command += ["--antlr-histogram", str(histogram)]
    raw = json.loads(_run("antlr_coverage", command, timeout).strip().splitlines()[-1])
    return {
        "coverage": raw["antlr_coverage"],
        "visited_rules": raw["antlr_rules_visited"],
        "total_rules": raw["antlr_rules_total"],
        "seeds": raw["seeds"],
        "unique_seeds": raw["unique_seeds"],
        "avg_seed_bytes": raw["avg_seed_bytes"],
        "elapsed_secs": raw["elapsed_secs"],
        "start_rule": raw["antlr_start_rule"],
        "vocabulary_size": raw["antlr_vocabulary_size"],
        "empty_traces": raw["antlr_empty_traces"],
        "timed_out_seeds": raw["antlr_timeouts"],
    }


def evaluate_unit(unit: GrammarUnit, args: argparse.Namespace, work_dir: Path) -> dict:
    if unit.duplicate_of is not None:
        return {"name": unit.name, "status": "skipped", "reason": f"same files as {unit.duplicate_of}"}
    start_symbol, start_source = resolve_start_rule(unit)
    if start_symbol is None:
        return {"name": unit.name, "status": "skipped", "reason": "no parser rules found"}
    start = {"start_rule": start_symbol, "start_rule_source": start_source}

    gen_dir = work_dir / "generator"
    seeds_dir = work_dir / "seeds"
    try:
        generator = build_generator(unit, start_symbol, gen_dir, args.generate_timeout)
        if args.process_only:
            return {"name": unit.name, "status": "ok", **start}
        separator = token_separator(unit.files, args.whitespace)
        start["separator"] = separator
        generate_inputs(
            generator,
            start_symbol,
            gen_dir,
            seeds_dir,
            1 if args.check_only else args.repetitions,
            separator,
            args.max_depth,
            args.max_tokens,
            args.random_seed,
            args.generate_timeout,
        )
        if args.check_only:
            return {"name": unit.name, "status": "ok", **start}
        measured = measure_coverage(
            unit,
            start_symbol,
            seeds_dir,
            args.seed_timeout,
            # every seed may use up its limit, plus time for the token vocabulary
            args.timeout or args.repetitions * args.seed_timeout + 600,
        )
    except Exception as err:  # noqa: BLE001 - every failure is a data point for the score
        return {"name": unit.name, "status": "error", "reason": str(err).strip(), **start}

    failure = tool_failure(measured)
    if failure is not None:
        return {"name": unit.name, "status": "error", "reason": failure, **start, **measured}
    return {"name": unit.name, "status": "ok", **start, **measured}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repetitions",
        type=int,
        default=100,
        help="inputs per grammar, all of them parsed with ANTLR (the slow step, about 0.5s each)",
    )
    parser.add_argument("--max-depth", type=int, default=DEFAULT_MAX_DEPTH, help="grammarinator --max-depth")
    parser.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS, help="grammarinator --max-tokens")
    parser.add_argument(
        "--whitespace",
        choices=["auto", "space", "none"],
        default="auto",
        help="what goes between two tokens; auto decides like babel-cli translate does for nautilus",
    )
    parser.add_argument("--random-seed", type=int, default=None, help="fixed seed for reproducible inputs")
    parser.add_argument(
        "--seed-timeout",
        type=int,
        default=DEFAULT_SEED_TIMEOUT,
        help="seconds antlr4-parse may take for one input; a slower one is killed and counted as timed out",
    )
    parser.add_argument(
        "--generate-timeout",
        type=int,
        default=DEFAULT_GENERATE_TIMEOUT,
        help="seconds grammarinator may take per grammar and step",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=None,
        help="seconds the coverage measurement may take per grammar (default: repetitions * seed timeout + 600)",
    )
    parser.add_argument(
        "--jobs",
        type=int,
        default=max(1, (os.cpu_count() or 2) // 2),
        help="grammars evaluated in parallel (each runs JVMs; times in the report grow with it)",
    )
    parser.add_argument(
        "--output-json", type=Path, default=None, help="write the per-grammar results and the summary to this file"
    )
    parser.add_argument("--limit", type=int, default=None, help="only evaluate the first N grammar units")
    parser.add_argument(
        "--grammars-dir", type=Path, default=None, help="reuse an existing grammars-v4 checkout instead of cloning"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--process-only", action="store_true", help="only run grammarinator-process on every grammar"
    )
    mode.add_argument(
        "--check-only",
        action="store_true",
        help="build every generator and generate one input; no antlr4-parse and no coverage",
    )
    return parser.parse_args(argv)


def main() -> None:
    args = parse_args()
    if not args.process_only and not args.check_only:
        build_coverage_tool()
    # antlr4-parse is called once per input: with the venv on PATH it is run directly instead of through `uv run`
    os.environ["PATH"] = f"{Path(sys.executable).parent}{os.pathsep}{os.environ.get('PATH', '')}"

    with tempfile.TemporaryDirectory(prefix="babel-grammarinator-eval-") as tmp:
        tmp_path = Path(tmp)

        if args.grammars_dir is not None:
            grammars_root = args.grammars_dir.resolve()
        else:
            grammars_root = clone_grammars_v4(tmp_path / "grammars-v4")
            prune_non_grammar_files(grammars_root)

        units = sorted(discover_units(grammars_root), key=lambda u: str(u.files[0]))
        if args.limit is not None:
            units = units[: args.limit]

        results_by_index: dict[int, dict] = {}
        with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
            futures = {
                pool.submit(evaluate_unit, unit, args, tmp_path / "work" / f"{index:04d}"): index
                for index, unit in enumerate(units)
            }
            for future in tqdm(as_completed(futures), total=len(futures)):
                result = future.result()
                results_by_index[futures[future]] = result
                print(
                    f"[{len(results_by_index)}/{len(units)}] {result['name']}: {result['status']}"
                    + (f" {result['coverage']:.2%}" if "coverage" in result else "")
                    + (f" ({result['reason'][:100]})" if result["status"] == "error" else ""),
                    file=sys.stderr,
                    flush=True,
                )
                write_results_json(args, [results_by_index[i] for i in sorted(results_by_index)])
        results = [results_by_index[i] for i in range(len(units))]

    report(results, args.process_only, args.check_only, "grammarinator")
    write_results_json(args, results)

