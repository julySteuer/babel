from grammarinator_antlr_test import root_grammar_files, token_separator


def _write(directory, name, source):
    path = directory / f"{name}.g4"
    path.write_text(source)
    return path


def test_imported_grammars_are_left_to_grammarinator(tmp_path):
    main = _write(tmp_path, "Main", "grammar Main;\nimport Common;\nstart : ID EOF ;\n")
    common = _write(tmp_path, "Common", "lexer grammar Common;\nID : [a-z]+ ;\n")

    assert root_grammar_files([main, common], "start") == [main]


def test_other_parser_grammars_of_a_unit_are_left_out_but_the_lexer_is_kept(tmp_path):
    parser = _write(tmp_path, "AParser", "parser grammar AParser;\nstart : ID EOF ;\n")
    other = _write(tmp_path, "BParser", "parser grammar BParser;\ndirective : ID ;\n")
    lexer = _write(tmp_path, "ALexer", "lexer grammar ALexer;\nID : [a-z]+ ;\n")

    assert root_grammar_files([parser, other, lexer], "start") == [parser, lexer]


def test_separator_is_empty_without_skipped_tokens(tmp_path):
    grammar = _write(tmp_path, "G", "grammar G;\nstart : A A ;\nA : 'a' ;\n")

    assert token_separator([grammar]) == ""


def test_separator_is_a_space_if_only_spaces_are_skipped(tmp_path):
    grammar = _write(tmp_path, "G", "grammar G;\nstart : A A ;\nA : 'a' ;\nWS : ' ' -> skip ;\n")

    assert token_separator([grammar]) == " "
    assert token_separator([grammar], "none") == ""
