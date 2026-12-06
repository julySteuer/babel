import pytest

from nautilus_antlr_test import GrammarUnit, count_coverage_rules

# rules the former regexes missed (after an `@init`, second on a line) next to the ones coverage leaves out
GRAMMAR = """grammar G;
first : second ; second : A ;
third
@init { x = 1; }
  : B ;
A : 'a' ; B : 'b' ;
KEYWORD : 'skip->' ;
fragment DIGIT : [0-9] ;
WS : ' ' -> skip ;
COMMENT : '#' ~[\\n]* -> channel(HIDDEN) ;
"""


def test_coverage_counts_all_rules_but_fragments_and_skipped_or_hidden_ones(tmp_path):
    (tmp_path / "G.g4").write_text(GRAMMAR)

    rules = count_coverage_rules(GrammarUnit(name="g", files=[tmp_path / "G.g4"]))

    assert rules == {"parser": ["first", "second", "third"], "lexer": ["A", "B", "KEYWORD"]}


def test_a_grammar_with_syntax_errors_has_no_rule_count(tmp_path):
    (tmp_path / "G.g4").write_text("grammar G;\na : B \nb : ;;; ((\n")

    with pytest.raises(RuntimeError, match="rule counting failed"):
        count_coverage_rules(GrammarUnit(name="g", files=[tmp_path / "G.g4"]))
