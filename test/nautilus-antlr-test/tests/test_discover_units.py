from pathlib import Path

from nautilus_antlr_test import discover_units, resolve_start_rule


def _grammar(root: Path, directory: str, files: dict[str, str], desc: str | None = "<desc/>") -> None:
    path = root / directory
    path.mkdir(parents=True)
    for name, source in files.items():
        (path / name).write_text(source)
    if desc is not None:
        (path / "desc.xml").write_text(desc)


G = "grammar G;\nfirst : second ;\nsecond : A ;\nA : 'a' ;\n"


def test_a_directory_with_desc_xml_is_one_unit_with_all_its_files(tmp_path):
    _grammar(tmp_path, "g", {"GLexer.g4": "lexer grammar GLexer;\nA : 'a' ;\n", "GParser.g4": "parser grammar GParser;\nstart : A ;\n"})

    (unit,) = discover_units(tmp_path)

    assert unit.name == "g"
    assert [f.name for f in unit.files] == ["GParser.g4", "GLexer.g4"]


def test_directories_without_desc_xml_are_not_units(tmp_path):
    _grammar(tmp_path, "copy/grammars-v4/g", {"G.g4": G}, desc=None)

    assert discover_units(tmp_path) == []


def test_identical_units_are_marked_as_duplicates(tmp_path):
    _grammar(tmp_path, "a", {"G.g4": G})
    _grammar(tmp_path, "b", {"G.g4": G})
    _grammar(tmp_path, "c", {"G.g4": G + "extra : A ;\n"})

    a, b, c = discover_units(tmp_path)

    assert (a.duplicate_of, b.duplicate_of, c.duplicate_of) == (None, "a", None)


def test_entry_point_of_the_desc_xml_beats_the_heuristic(tmp_path):
    _grammar(tmp_path, "g", {"G.g4": G}, desc="<desc><entry-point>second</entry-point></desc>")

    (unit,) = discover_units(tmp_path)

    assert unit.entry_point == "second"
    assert resolve_start_rule(unit) == ("second", "desc.xml")


def test_unknown_entry_point_falls_back_to_the_heuristic(tmp_path):
    _grammar(tmp_path, "g", {"G.g4": G}, desc="<desc><entry-point>nope</entry-point></desc>")

    (unit,) = discover_units(tmp_path)

    assert resolve_start_rule(unit) == ("first", "heuristic")


def test_no_entry_point_uses_the_heuristic_and_no_parser_rules_gives_none(tmp_path):
    _grammar(tmp_path, "g", {"G.g4": G})
    _grammar(tmp_path, "l", {"L.g4": "lexer grammar L;\nA : 'a' ;\n"})

    g, l = discover_units(tmp_path)

    assert resolve_start_rule(g) == ("first", "heuristic")
    assert resolve_start_rule(l) == (None, "")
