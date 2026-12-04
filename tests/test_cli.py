from pathlib import Path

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


@pytest.mark.parametrize(
    "argv",
    [
        ["extract", "-j", "a.json", "-d", "dir"],
        ["extract", "-d", "dir", "-o", "out.tsv", "-z", "corpus.zip"],
    ],
)
def test_extract_mutually_exclusive_options(argv, capsys):
    with pytest.raises(SystemExit) as excinfo:
        build_parser().parse_args(argv)
    assert excinfo.value.code == 2
    assert "not allowed with argument" in capsys.readouterr().err
