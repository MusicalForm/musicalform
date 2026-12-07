"""Marker and beat rows of the form label table, the beat grid, and ``extract -t``."""

import json
import zipfile

import frictionless
import pandas as pd
import pytest

from musicalform.cli.main import run
from musicalform.table import COLUMNS, LABEL_COLUMNS, form_label_table
from musicalform.tilia import BeatGrid

from .conftest import beat_timeline, make_component, marker_timeline, write_tilia_json
from .test_extract import fake_package, read_table

# A piece in 3/4 with a one-beat pickup and a repeat of mm. 1-2, one beat per second:
# beat times 0-14, measures 0 | 1 2 :| 1 2 | 3 (two beats), recording 16 seconds long.
TIMES = [float(t) for t in range(15)]
BEATS_IN_MEASURE = [1, 3, 3, 3, 3, 2]
MEASURE_NUMBERS = [0, 1, 2, 1, 2, 3]
MEDIA = {"title": "Test piece", "media length": 16.0}


def piece_timelines(beats=None):
    return [
        marker_timeline("Cadences", [(6.95, "HC (I)"), (5.5, "PAC"), (0.5, "IAC", "pickup"), (14.5, "PAC (I)")]),
        marker_timeline("Cadences (Alternative)", [(4.0, "IAC")]),
        marker_timeline("Comments", [(3.0, "note")]),
        beats or beat_timeline(TIMES, BEATS_IN_MEASURE, MEASURE_NUMBERS, beat_pattern=[3]),
    ]


FORM = [
    make_component("a: ant", 0.0, 7.0),
    make_component("cons", 7.0, 15.0),
    make_component("theme|pd", 0.0, 15.0, level=2),
]


@pytest.fixture
def piece(tmp_path):
    return write_tilia_json(tmp_path / "piece1.json", {"Form": FORM}, MEDIA, piece_timelines())


def grid_of(timeline, media_duration=16.0):
    props = {k: v for k, v in timeline.items() if k != "components"}
    return BeatGrid.from_timeline(props, timeline["components"], media_duration)


# ---------------------------------------------------------------------------
# Beat numbers from the layout
# ---------------------------------------------------------------------------


def test_pickup_beats_count_as_in_a_full_measure():
    grid = grid_of(beat_timeline(TIMES, BEATS_IN_MEASURE, MEASURE_NUMBERS))
    numbers = [(b.measure, b.beat, b.measure_index) for b in grid.beats]
    assert numbers[:5] == [(0, 3, 1), (1, 1, 2), (1, 2, 2), (1, 3, 2), (2, 1, 3)]
    assert numbers[-2:] == [(3, 1, 6), (3, 2, 6)]
    assert grid.beats[0].tilia_beat == 1


def test_misnumbered_final_measure_is_numbered_from_the_layout():
    # TiLiA before 0.7.7 exported the last beats of the final measure as 2, 2, 2
    numbers = [(1, 1), (1, 2), (1, 3), (1, 4), (2, 1), (2, 2), (2, 2), (2, 2)]
    timeline = beat_timeline([float(t) for t in range(8)], [4, 4], [1, 2], numbers=numbers)
    grid = grid_of(timeline, media_duration=9.0)
    assert [(b.measure, b.beat) for b in grid.beats[4:]] == [(2, 1), (2, 2), (2, 3), (2, 4)]


def test_components_numbers_when_layout_disagrees():
    numbers = [(0, 1), (1, 1), (1, 2), (1, 3), (2, 1), (2, 2), (2, 3)]
    timeline = beat_timeline([float(t) for t in range(7)], [3, 3, 3], [1, 2, 3], numbers=numbers)
    grid = grid_of(timeline)
    assert [(b.measure, b.beat, b.measure_index) for b in grid.beats] == [
        (0, 3, 1),
        (1, 1, 2),
        (1, 2, 2),
        (1, 3, 2),
        (2, 1, 3),
        (2, 2, 3),
        (2, 3, 3),
    ]


def test_beat_timeline_without_numbers_gives_no_grid():
    assert BeatGrid.from_timeline({"kind": "Beat"}, [{"time": 0.0}]) is None


@pytest.mark.parametrize(
    "time, expected",
    [
        (7.0, (1, 1, 4)),  # on a beat
        (6.95, (1, 1, 4)),  # less than a tenth of a beat early
        (7.05, (1, 1, 4)),  # less than a tenth of a beat late
        (6.85, (2, 3.85, 3)),  # earlier than that
        (7.15, (1, 1.15, 4)),  # later than that
        (5.5, (2, 2.5, 3)),  # between two beats
        (0.5, (0, 3.5, 1)),  # between the pickup and the downbeat
        (-1.0, (0, 3, 1)),  # before the first beat
        (14.5, (3, 2, 6)),  # after the last beat
    ],
)
def test_marker_position(time, expected):
    grid = grid_of(beat_timeline(TIMES, BEATS_IN_MEASURE, MEASURE_NUMBERS))
    assert grid.position(time) == expected


# ---------------------------------------------------------------------------
# Hierarchy columns with TiLiA's rules
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "start, end, expected",
    [
        (0.0, 7.0, (0, 1, 3, 1, (3, 0))),  # ends at the repeat sign: 3.1, not 1.1
        (7.0, 15.0, (1, 1, 3, 3, (2, 2))),  # ends with the recording, inside the incomplete last measure
        (1.5, 4.0, (1, 1, 2, 1, (1, 0))),  # a start halfway between two beats gets the earlier one
        (4.0, 4.2, (2, 1, 2, 1, (0, 0))),  # too short to reach the next beat
    ],
)
def test_hierarchy_position(start, end, expected):
    grid = grid_of(beat_timeline(TIMES, BEATS_IN_MEASURE, MEASURE_NUMBERS, beat_pattern=[3]))
    assert grid.hierarchy_position(start, end) == expected


def test_hierarchy_columns_recomputed_where_tilia_misnumbered(tmp_path):
    numbers = [(1, 1), (1, 2), (1, 3), (1, 4), (2, 1), (2, 2), (2, 2), (2, 2)]
    beats = beat_timeline([float(t) for t in range(8)], [4, 4], [1, 2], numbers=numbers)
    # the values that TiLiA 0.7.5 exported for these components
    form = [
        make_component("bi", 0.0, 4.0, end_measure=2, end_beat=1, length_in_measures=[1, 0]),
        make_component("ci", 4.0, 7.0, start_measure=2, end_measure=2, end_beat=2, length_in_measures=[0, 1]),
    ]
    path = write_tilia_json(tmp_path / "p.json", {"Form": form}, {"media length": 9.0}, [beats])
    df, _ = form_label_table(path, corpus="c", timelines=["form"])
    columns = ["start_measure", "start_beat", "end_measure", "end_beat", "length_in_measures"]
    assert df[columns].values.tolist() == [[1, 1, 2, 1, "[1, 0]"], [2, 1, 2, 4, "[0, 3]"]]


# ---------------------------------------------------------------------------
# Rows of the table
# ---------------------------------------------------------------------------


def test_rows_of_all_kinds(piece):
    df, errors = form_label_table(piece, corpus="c")
    assert tuple(df.columns) == COLUMNS
    assert df.kind.value_counts().to_dict() == {"beat": 15, "marker": 5, "hierarchy": 3}
    assert list(df.timeline.unique()) == ["Form", "Cadences", "Cadences (Alternative)", "Measures"]
    assert errors == []
    assert (df[df.kind == "hierarchy"].alternative == "").all()


def test_marker_rows(piece):
    df, _ = form_label_table(piece, corpus="c", timelines=["cadences"])
    columns = ["timeline", "alternative", "time", "measure", "beat", "measure_index", "label", "comments"]
    assert df[columns].values.tolist() == [
        ["Cadences", 0, 0.5, 0, 3.5, 1, "IAC", "pickup"],
        ["Cadences", 0, 5.5, 2, 2.5, 3, "PAC", ""],
        ["Cadences", 0, 6.95, 1, 1, 4, "HC (I)", ""],
        ["Cadences", 0, 14.5, 3, 2, 6, "PAC (I)", ""],
        ["Cadences (Alternative)", 1, 4.0, 2, 1, 3, "IAC", ""],
    ]
    empty = ["level", "nth_on_level", "interpretation", "start", "end", "start_measure", "length_in_measures"]
    empty += list(LABEL_COLUMNS)
    assert (df[empty] == "").all().all()


def test_beat_rows_reproduce_measure_numbers(piece):
    df, _ = form_label_table(piece, corpus="c", timelines=["measures"])
    assert set(df.timeline) == {"Measures"}
    assert df.time.tolist() == TIMES
    per_measure = df.drop_duplicates("measure_index")
    assert per_measure.measure.tolist() == MEASURE_NUMBERS
    assert per_measure.measure_index.tolist() == [1, 2, 3, 4, 5, 6]
    assert df.beat.tolist()[:4] == [3, 1, 2, 3]
    assert (df[["level", "interpretation", "alternative", "label", "comments"]] == "").all().all()


def test_marker_labels_are_not_validated(tmp_path):
    timelines = [marker_timeline("Cadences", [(1.0, "not a form label (x")])]
    path = write_tilia_json(tmp_path / "p.json", {"Form": [make_component("bi", 0.0, 2.0)]}, None, timelines)
    df, errors = form_label_table(path, corpus="c")
    assert errors == []
    marker = df[df.kind == "marker"].iloc[0]
    assert (marker.label, marker.time, marker.measure) == ("not a form label (x", 1.0, "")


@pytest.mark.parametrize(
    "timelines, kinds",
    [
        (["form"], {"hierarchy"}),
        (["cadences"], {"marker"}),
        (["measures"], {"beat"}),
        (["form", "measures"], {"hierarchy", "beat"}),
    ],
)
def test_selection(piece, timelines, kinds):
    df, _ = form_label_table(piece, corpus="c", timelines=timelines)
    assert set(df.kind) == kinds


def test_no_table_without_selected_timeline(tmp_path):
    path = write_tilia_json(tmp_path / "p.json", {}, None, [marker_timeline("Comments", [(1.0, "x")])])
    assert form_label_table(path, corpus="c") is None
    path = write_tilia_json(tmp_path / "q.json", {}, None, [marker_timeline("Cadences", [(1.0, "PAC")])])
    assert form_label_table(path, corpus="c", timelines=["form"]) is None
    assert len(form_label_table(path, corpus="c")[0]) == 1


# ---------------------------------------------------------------------------
# extract -t
# ---------------------------------------------------------------------------


def test_extract_timelines_option(piece, capsys):
    table = piece.parent / "out.tsv"
    assert run(["extract", "-j", str(piece), "-o", str(table), "-t", "cadences", "measures"]) == 0
    assert "(5 markers, 15 beats)" in capsys.readouterr().out
    df = read_table(table)
    assert set(df.kind) == {"marker", "beat"}
    assert frictionless.validate(str(piece.parent / "out.resource.json")).valid


def test_extract_default_includes_all_timelines(piece, capsys):
    assert run(["extract", "-j", str(piece)]) == 0
    assert "(3 hierarchy components, 5 markers, 15 beats)" in capsys.readouterr().out
    assert set(read_table(piece.parent / "piece1.lcma_labels.tsv").kind) == {"hierarchy", "marker", "beat"}


def test_extract_unknown_timeline(piece):
    with pytest.raises(SystemExit) as excinfo:
        run(["extract", "-j", str(piece), "-t", "comments"])
    assert excinfo.value.code == 2


def test_extract_json_without_selected_timeline(tmp_path, capsys):
    path = write_tilia_json(tmp_path / "p.json", {}, None, [marker_timeline("Cadences", [(1.0, "PAC")])])
    assert run(["extract", "-j", str(path), "-t", "form"]) == 2
    assert "is not a TiLiA export with a selected timeline (form)" in capsys.readouterr().err
    assert sorted(p.name for p in tmp_path.iterdir()) == ["p.json"]


def test_extract_to_package_end_to_end(tmp_path):
    corpus = tmp_path / "corpus"
    write_tilia_json(corpus / "a" / "piece1.json", {"Form": FORM}, MEDIA, piece_timelines())
    write_tilia_json(corpus / "b" / "piece2.json", {"Form": FORM[:1], "Form (Alternative)": FORM[1:]}, MEDIA)
    zip_path, descriptor_path = fake_package(tmp_path / "release")
    assert run(["extract", "-d", str(corpus), "-z", str(zip_path)]) == 0
    assert frictionless.validate(str(descriptor_path)).valid
    with zipfile.ZipFile(zip_path) as zf:
        df = pd.read_csv(zf.open("corpus.lcma_labels.tsv"), sep="\t", keep_default_na=False, dtype=str)
    assert df.groupby(["piece", "kind"]).size().to_dict() == {
        ("piece1", "beat"): 15,
        ("piece1", "hierarchy"): 3,
        ("piece1", "marker"): 5,
        ("piece2", "hierarchy"): 3,
    }
    beats = df[df.kind == "beat"]
    assert beats.drop_duplicates("measure_index").measure.tolist() == [str(m) for m in MEASURE_NUMBERS]
    markers = df[df.kind == "marker"]
    assert markers.beat.tolist() == ["3.5", "2.5", "1", "2", "1"]
    assert markers.alternative.tolist() == ["0", "0", "0", "0", "1"]
    assert set(markers.interpretation) == {""}
    resource = json.loads(descriptor_path.read_text(encoding="utf-8"))["resources"][1]
    assert [field["name"] for field in resource["schema"]["fields"]] == list(COLUMNS)
    rows = frictionless.Package(str(descriptor_path)).get_resource("corpus.lcma_labels").read_rows()
    assert {row["kind"] for row in rows} == {"hierarchy", "marker", "beat"}
