from pathlib import Path

import pandas as pd
import pytest

from musicalform.cli.main import build_parser, run


@pytest.mark.parametrize(
    "argv, expected",
    [
        ([], "usage: musicalform [-h]"),
        (["validate"], "usage: musicalform validate"),
        (["validate", "-v"], "usage: musicalform validate"),
        (["extract"], "usage: musicalform extract"),
        (["extract", "-v"], "usage: musicalform extract"),
        (["convert"], "usage: musicalform convert"),
        (["convert", "-a"], "usage: musicalform convert"),
    ],
)
def test_help_shown_without_input(argv, expected, capsys):
    run(argv)
    captured = capsys.readouterr()
    assert captured.out.startswith(expected)
    assert captured.err == ""


def test_tilde_expanded_in_path_options(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    args = build_parser().parse_args(["extract", "-d", "~/annotations", "-o", "~/reports"])
    assert Path(args.directory) == tmp_path / "annotations"
    assert Path(args.output) == tmp_path / "reports"


def test_tilde_expanded_in_zip_option(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    args = build_parser().parse_args(["extract", "-j", "~/piece.json", "-z", "~/corpus.zip"])
    assert Path(args.json) == tmp_path / "piece.json"
    assert Path(args.zip) == tmp_path / "corpus.zip"


@pytest.mark.parametrize("option", ["-j", "-d"])
def test_validate_no_longer_accepts_json_options(option, capsys):
    with pytest.raises(SystemExit) as excinfo:
        build_parser().parse_args(["validate", option, "somewhere"])
    assert excinfo.value.code == 2


def test_extract_mutually_exclusive_options(capsys):
    with pytest.raises(SystemExit) as excinfo:
        build_parser().parse_args(["extract", "-j", "a.json", "-d", "dir"])
    assert excinfo.value.code == 2
    assert "not allowed with argument" in capsys.readouterr().err


def test_extract_output_and_zip_parse_together():
    args = build_parser().parse_args(["extract", "-d", "dir", "-z", "corpus.zip", "-o", ".csv"])
    assert (args.zip, args.output) == ("corpus.zip", ".csv")


@pytest.mark.parametrize("value", [".csv", ".tsv", "out/.csv"])
def test_bare_suffix_survives_expand_path(value):
    args = build_parser().parse_args(["extract", "-d", "dir", "-o", value])
    assert args.output == value


def test_validate_report_tsv_is_tab_separated(tmp_path):
    report = tmp_path / "report.tsv"
    assert run(["validate", "-e", "bi", "-o", str(report)]) == 0
    assert report.read_bytes() == b"passing\texpression\toutput\nTrue\tbi\tbi\n"


def test_validate_report_csv_is_comma_separated(tmp_path):
    report = tmp_path / "report.csv"
    assert run(["validate", "-e", "bi", "-o", str(report)]) == 0
    assert report.read_text(encoding="utf-8").splitlines()[0] == "passing,expression,output"


def test_validate_unparsable_expression_exits_1_without_traceback(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    report = tmp_path / "report.tsv"
    assert run(["validate", "-e", "xyz(", "-o", str(report)]) == 1
    err = capsys.readouterr().err
    assert err.startswith("musicalform validate: error: 'xyz(' does not parse:")
    assert "Traceback" not in err
    assert report.read_text(encoding="utf-8").splitlines()[1].startswith("False\txyz(\t")


def test_validate_unparsable_file_exits_1(tmp_path, capsys):
    label = tmp_path / "label.txt"
    label.write_text("xyz(", encoding="utf-8")
    assert run(["validate", "-f", str(label)]) == 1
    assert "does not parse" in capsys.readouterr().err


def test_grammar_validate_script_runs():
    import subprocess
    import sys

    script = Path(__file__).parents[1] / "grammar" / "validate.py"
    result = subprocess.run([sys.executable, str(script), "-e", "bi"], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "FormLabel" in result.stdout or "AnnotationLabel" in result.stdout


def test_parse_file_equals_parse_expression_for_label_with_spaces(tmp_path):
    from musicalform.cli.validate import parse_expression_as_objects, parse_file_as_objects

    expression = 'pres [(A,B+,C*)] - pres > cont [[A!**,B**]] - pres>cont|"pd" [A°^,B**]'
    label = tmp_path / "label.txt"
    label.write_bytes((expression + "\r\n").encode("utf-8"))
    assert parse_file_as_objects(label) == parse_expression_as_objects(expression)


def test_grammar_test_symbol_parses():
    test_symbol = Path(__file__).parents[1] / "grammar" / "test_symbol"
    assert run(["validate", "-f", str(test_symbol)]) == 0


def test_validate_expression_writes_parse_log_and_names_it(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert run(["validate", "-e", "cad - cnt"]) == 1
    err = capsys.readouterr().err
    assert err == (
        "musicalform validate: error: 'cad - cnt' does not parse: column 5: Parser \"Label\" stopped before end, "
        "at: »cnt« Terminating parser. (columns count in 'cad-cnt', the label without spaces). "
        "Parsing history: expression.parse_log.html\n"
    )
    html = (tmp_path / "expression.parse_log.html").read_text(encoding="utf-8")
    assert html.startswith("<!DOCTYPE html>")
    assert "Parsing history of &#x27;cad-cnt&#x27;" in html
    assert "ERROR: 1040" in html
    # once the expression parses, the stale parsing history is removed
    assert run(["validate", "-e", "cad - cont"]) == 0
    assert not (tmp_path / "expression.parse_log.html").exists()


def test_validate_file_writes_parse_log_next_to_file(tmp_path, capsys):
    label = tmp_path / "labels" / "x.txt"
    label.parent.mkdir()
    label.write_text("pd [[A,B]]", encoding="utf-8")
    assert run(["validate", "-f", str(label)]) == 1
    log = tmp_path / "labels" / "x.parse_log.html"
    assert f"Parsing history: {log}" in capsys.readouterr().err
    assert log.is_file()


def test_validate_report_names_parse_log(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert run(["validate", "-e", "bi'", "-o", "report.tsv"]) == 1
    report = pd.read_csv(tmp_path / "report.tsv", sep="\t")
    assert report.output[0] == (
        'column 4: Parser "Label" stopped before end, at: »« Terminating parser. '
        "Parsing history: expression.parse_log.html"
    )


def test_validate_csv_writes_one_parse_log_per_failing_line(tmp_path):
    cases = tmp_path / "cases.csv"
    cases.write_text('expression\nbi\ncad - cnt\n"pd [[A,B]]"\n', encoding="utf-8")
    assert run(["validate", "-c", str(cases)]) == 0
    log_dir = tmp_path / "cases.parse_logs"
    assert sorted(p.name for p in log_dir.iterdir()) == ["line3.html", "line4.html"]
    df = pd.read_csv(cases)
    assert list(df.passing) == [True, False, False]
    assert df.output[1].endswith(f"Parsing history: {log_dir / 'line3.html'}")
    # when every expression parses, the directory of parsing histories is removed
    cases.write_text("expression\nbi\n", encoding="utf-8")
    assert run(["validate", "-c", str(cases)]) == 0
    assert not log_dir.exists()


def test_validate_csv_without_expression_column_exits_1(tmp_path, capsys):
    cases = tmp_path / "cases.csv"
    cases.write_text("x\n1\n", encoding="utf-8")
    assert run(["validate", "-c", str(cases)]) == 1
    assert capsys.readouterr().err == "musicalform validate: error: CSV file must contain an 'expression' column\n"


def test_validate_prints_label_formatted_like_black(capsys):
    test_symbol = Path(__file__).parents[1] / "grammar" / "test_symbol"
    assert run(["validate", "-f", str(test_symbol)]) == 0
    out = capsys.readouterr().out
    assert out.startswith(
        "AnnotationLabel(\n"
        "    name=None,\n"
        "    form_labels=[\n"
        "        FormLabel(\n"
        "            function=SpecificFunction(name=presentation),\n"
        "            material=MaterialReferences(\n"
        "                references=(\n"
        "                    SingleReference(reference='A', operators=()),\n"
    )
    assert max(len(line) for line in out.splitlines()) <= 120
    assert out.endswith("    ],\n)\n")


def test_validate_prints_short_label_on_one_line(capsys):
    assert run(["validate", "-e", "bi"]) == 0
    assert capsys.readouterr().out == (
        "AnnotationLabel(name=None, form_labels=[FormLabel(function=SpecificFunction(name=basic_idea))])\n"
    )
