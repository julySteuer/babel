# grammarinator-antlr-test

ANTLR rule coverage of **blackbox grammarinator** (generation only, no population / mutation / recombination) across
[antlr/grammars-v4](https://github.com/antlr/grammars-v4): the counterpart of `nautilus-antlr-test`.

```bash
uv run --all-packages grammarinator-antlr-test --repetitions 100 --output-json grammarinator.json
```

Needs Java and cargo. `--grammars-dir` reuses a checkout, `--limit` evaluates the first N grammars,
`--check-only` / `--process-only` skip the ANTLR step. `--help` lists the rest.

## Same as nautilus-antlr-test

- grammar discovery, deduplication, start rule, summary and report (imported from it)
- coverage = visited ANTLR rules (parser rules and visible lexer rules) / all of them, over all inputs of a grammar.
  The `antlr_coverage` binary in `nautilus-grammar-performance` shares `antlr.rs` with the nautilus runs.
- token separator: what `babel-cli translate --whitespace auto` would pick

## Differences

- **No input selection.** nautilus-antlr-test by default generates `--candidates 100000` trees and parses only the
  deepest `--repetitions`. Here every generated input is parsed. For plain random generation on both sides, run
  nautilus with `--candidates 0`.
- **Size limits.** `--max-depth 30 --max-tokens 1000` instead of nautilus' `--depth` (a budget in tree nodes). The
  numbers are not equivalent, and coverage depends on them.
- Grammars are processed with `--no-actions -D superClass=Generator`: actions, predicates and base classes target
  ANTLR's own languages.
- Grammars grammarinator cannot turn into a working generator count as errors and are not part of the average. To
  compare the averages of the two tools, restrict both to the grammars that are `ok` in both JSON files.
