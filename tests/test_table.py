import json

import pytest

from musicalform import __version__
from musicalform.table import COLUMNS, LabelError, form_label_table, sort_components, write_label_errors

from .conftest import make_component, write_tilia_json


@pytest.fixture
def piece(tmp_path):
    """One piece with two hierarchy timelines covering the cases of the form label table."""
    form = [
        # given in TiLiA's export order: all level-1 components first, then level 2, then level 3
        make_component("bi", 0.0, 2.0, level=1),
        make_component("ci", 2.0, 4.0, level=1),
        make_component("y: frag/cad", 6.0, 8.0, level=1),
        make_component("a: ant", 0.0, 4.0, level=2),
        make_component("cad - cont", 6.0, 8.0, level=2),
        make_component("ant|pd [A]", 4.0, 6.0, level=2),
        make_component("theme|pd", 0.0, 8.0, level=3),
        make_component("%!", 8.0, 16.0, level=3, length_in_measures=[-4, 1]),
        make_component("cad - cnt", 16.0, 18.0, level=1),
    ]
    alternative = [make_component("bi? /", 0.0, 2.0), make_component("%$var", 2.0, 4.0)]
    return write_tilia_json(tmp_path / "piece01.json", {"Form": form, "Form (Alternative)": alternative})


@pytest.fixture
def table(piece):
    df, errors = form_label_table(piece, corpus="corpus")
    return df, errors


def rows_of(df, timeline="Form"):
    return df[df.timeline == timeline].to_dict("records")


def test_columns_and_identifiers(table):
    df, _ = table
    assert tuple(df.columns) == COLUMNS
    assert set(df.corpus) == {"corpus"}
    assert set(df.piece) == {"piece01"}
    assert list(df.timeline.unique()) == ["Form", "Form (Alternative)"]
    assert set(df.component_id) == {""}
    assert not df.isna().any().any()


def test_row_order_by_start_then_level_descending(table):
    df, _ = table
    components = df[(df.timeline == "Form") & (df.interpretation == 0)]
    assert list(components.label) == [
        "theme|pd",  # start 0, level 3
        "a: ant",  # start 0, level 2
        "bi",  # start 0, level 1
        "ci",
        "ant|pd [A]",
        "cad - cont",  # start 6, level 2
        "y: frag/cad",  # start 6, level 1
        "%!",
        "cad - cnt",
    ]
    assert list(zip(components.level, components.nth_on_level)) == [
        (3, 0),
        (2, 0),
        (1, 0),
        (1, 1),
        (2, 1),
        (2, 2),
        (1, 2),
        (3, 1),
        (1, 3),
    ]


def test_sort_is_stable():
    first = make_component("bi", 0.0, 1.0, level=1, comments="first")
    second = make_component("ci", 0.0, 1.0, level=1, comments="second")
    assert [c["comments"] for c in sort_components([first, second])] == ["first", "second"]
    assert [c["comments"] for c in sort_components([second, first])] == ["second", "first"]


def test_component_with_two_form_labels(table):
    df, _ = table
    rows = [r for r in rows_of(df) if r["label"] == "cad - cont"]
    assert [(r["level"], r["nth_on_level"], r["interpretation"], r["form_label"], r["function"]) for r in rows] == [
        (2, 2, 0, "cad", "cad"),
        (2, 2, 1, "cont", "cont"),
    ]
    assert rows[0]["start"] == rows[1]["start"] == 6.0
    assert rows[0]["level"] == rows[1]["level"] == 2


def test_named_component(table):
    df, _ = table
    (row,) = [r for r in rows_of(df) if r["label"] == "a: ant"]
    assert row["name"] == "a"
    assert row["form_label"] == "ant"
    assert row["function"] == "ant"


def test_type_and_material(table):
    df, _ = table
    (row,) = [r for r in rows_of(df) if r["label"] == "ant|pd [A]"]
    assert (row["function"], row["type"], row["material"]) == ("ant", "pd", "A")
    assert row["certainty"] == "default"
    assert row["placeholder"] == row["combinator"] == row["name"] == ""


def test_binary_function(table):
    df, _ = table
    (row,) = [r for r in rows_of(df) if r["label"] == "y: frag/cad"]
    assert row["name"] == "y"
    assert row["function"] == "frag / cad"
    assert row["form_label"] == "frag / cad"


def test_placeholders(table):
    df, _ = table
    (repeat,) = [r for r in rows_of(df) if r["label"] == "%!"]
    assert (repeat["placeholder"], repeat["material"], repeat["form_label"]) == ("%", "_!", "% [_!]")
    assert repeat["function"] == repeat["certainty"] == repeat["type"] == ""
    assert repeat["length_in_measures"] == "[-4, 1]"
    (variable,) = [r for r in rows_of(df, "Form (Alternative)") if r["label"] == "%$var"]
    assert (variable["placeholder"], variable["material"]) == ("%", "_$var")


def test_certainty_and_combinator(table):
    df, _ = table
    (row,) = [r for r in rows_of(df, "Form (Alternative)") if r["label"] == "bi? /"]
    assert row["form_label"] == "bi? /"
    assert row["certainty"] == "uncertain"
    assert row["combinator"] == "/"


def test_label_that_does_not_parse(table):
    df, errors = table
    rows = [r for r in rows_of(df) if r["label"] == "cad - cnt"]
    assert len(rows) == 1
    (row,) = rows
    assert row["interpretation"] == 0
    assert row["nth_on_level"] == 3
    assert row["start"] == 16.0 and row["level"] == 1
    label_columns = COLUMNS[COLUMNS.index("label") + 1 :]  # noqa: E203
    assert all(row[column] == "" for column in label_columns)
    assert len(errors) == 1
    error = errors[0]
    assert (error.piece, error.timeline, error.level, error.nth_on_level, error.label) == (
        "piece01",
        "Form",
        1,
        3,
        "cad - cnt",
    )
    assert error.message


def test_two_timelines_number_components_separately(table):
    df, _ = table
    alternative = df[df.timeline == "Form (Alternative)"]
    assert list(alternative.nth_on_level) == [0, 1]


def test_tilia_values_copied_unchanged_without_beat_timeline(table):
    df, _ = table
    (row,) = [r for r in rows_of(df) if r["label"] == "bi"]
    assert row["length_in_measures"] == "[1, 0]"
    assert (row["start_measure"], row["start_beat"], row["end_measure"], row["end_beat"]) == (1, 1, 2, 1)
    assert (row["pre_start"], row["post_end"], row["length"]) == (0.0, 2.0, 2.0)
    assert "formal_type" not in df.columns
    assert set(df.kind) == {"hierarchy"}  # the component's own kind "HIERARCHY" is not copied


def test_row_count(table):
    df, _ = table
    assert len(df) == 12  # 11 components, one of which has two form labels
    assert len(df[["timeline", "level", "nth_on_level"]].drop_duplicates()) == 11


@pytest.mark.parametrize(
    "content",
    [
        {"something": [], "timelines": []},  # first key is not 'timelines'
        {"timelines": [{"kind": "Beat", "name": "Measures", "components": [{"time": 0.0}]}]},
        {"timelines": [{"kind": "Hierarchy", "name": "Form", "components": []}]},
    ],
)
def test_no_table_without_hierarchy_timeline(content, tmp_path):
    path = tmp_path / "other.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    assert form_label_table(path, corpus="c") is None


def test_no_table_for_invalid_json(tmp_path):
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    assert form_label_table(path, corpus="c") is None


def test_write_label_errors(tmp_path, capsys):
    errors_file = tmp_path / "x.lcma_labels.errors"
    errors = [LabelError("D790ländler07", "Form", 1, 7, "cad - cnt", "first line\nsecond line")]
    assert write_label_errors(errors, errors_file, verbose=True)
    lines = errors_file.read_text(encoding="utf-8").splitlines()
    assert lines[0] == (
        f"Labels that do not parse under the musicalform grammar (musicalform {__version__}). "
        'To reproduce a single error: musicalform validate -e "<label>"'
    )
    assert lines[1:] == [
        "D790ländler07\tForm\tlevel 1, nth_on_level 7\tcad - cnt",
        "    first line",
        "    second line",
    ]
    assert "level 1, nth_on_level 7" in capsys.readouterr().out
    assert not write_label_errors([], errors_file)
    assert not errors_file.exists()


@pytest.mark.parametrize("label", ["", "   "])
def test_empty_label(label, tmp_path):
    path = write_tilia_json(
        tmp_path / "p.json", {"Form": [make_component("bi", 0.0, 1.0), make_component(label, 1.0, 2.0)]}
    )
    df, errors = form_label_table(path, corpus="c")
    assert len(df) == 2
    row = df.iloc[1].to_dict()
    assert (row["level"], row["nth_on_level"], row["interpretation"], row["label"]) == (1, 1, 0, label)
    assert all(row[column] == "" for column in ("name", "form_label", "function", "certainty"))
    assert errors == [LabelError("p", "Form", 1, 1, label, "empty label")]
