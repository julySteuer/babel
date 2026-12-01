# antlr-grammar-stats

Counts the rules that exist in an ANTLR4 grammar unit. It parses the `.g4` files with the
[ANTLRv4 grammar of grammars-v4](https://github.com/antlr/grammars-v4/tree/master/antlr/antlr4) and collects the
rule definitions with a listener. It does not parse any inputs and measures no coverage.

```sh
uv run scripts/antlr-grammar-stats/antlr_grammar_stats.py MyLexer.g4 MyParser.g4
uv run scripts/antlr-grammar-stats/antlr_grammar_stats.py path/to/grammar-directory --json
```

All arguments together form one grammar unit. A directory stands for the `.g4` files directly in it.

| Column     | Meaning                                                                    |
|------------|----------------------------------------------------------------------------|
| `parser`   | parser rules                                                               |
| `lexer`    | lexer rules that are not fragments, including skipped and hidden ones      |
| `fragment` | `fragment` lexer rules                                                     |
| `total`    | the sum of the three                                                       |

- `--json` also lists, as `skipped_or_hidden`, the lexer rules with `-> skip` or `-> channel(HIDDEN)`.
  `nautilus-antlr-test` uses this: its coverage counts the `parser` rules and the `lexer` rules that are not in that list.
- Only rules written in the given files are counted. `import`ed grammars have to be passed too. Tokens declared in
  `tokens { }` and the implicit tokens of literals such as `'('` are not rules.
- In the `unit` row a name defined in several files counts once.
- Syntax errors are printed and the exit code is 1, because rules may be missing then.

The first run needs network access and Java: it downloads the grammar at the commit set in
`GRAMMARS_V4_COMMIT` and generates the parser into `_generated/`.
