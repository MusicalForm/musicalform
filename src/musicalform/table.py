"""The form label table: one row per form label of the hierarchy components in TiLiA JSON exports.

The table can also hold the markers of the TiLiA timelines named ``Cadences...`` and the beats of the beat
timeline (see :data:`TIMELINE_SELECTIONS`). The column ``kind`` tells the three kinds of rows apart. Marker
and beat rows leave the hierarchy and label columns empty and fill ``time``, ``measure``, ``beat`` and
``measure_index`` from the beat grid (:class:`musicalform.tilia.BeatGrid`). Marker labels are not parsed.

A hierarchy component whose label joins several form labels with ``-`` yields one row per form label
(one per interpretation), and the component's columns are repeated on each row. A component whose label does
not parse yields a single row with ``interpretation`` 0 and empty label columns after ``label``; its
parser message is collected as a :class:`LabelError`. The columns are those of the Table Schema
``schemas/<FACET>.schema.yaml``.

A component is addressed by ``(timeline, level, nth_on_level)``: ``nth_on_level`` counts the components of
one level of one timeline from 0 in order of start time. The rows of a timeline are ordered by
start time, and components with the same start time from the highest level down (:func:`sort_components`).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

import pandas as pd

from musicalform import __version__
from musicalform.core import AnnotationLabel, FormLabel, PlaceholderLabel
from musicalform.tilia import BeatGrid, is_number, iter_timelines, kind_to_short

FACET = "lcma_labels"
"""Name of the table. It names the schema file, the resources, and the files written by ``extract``."""

TILIA_COLUMNS = (
    "start",
    "end",
    "pre_start",
    "post_end",
    "length",
    "start_measure",
    "start_beat",
    "end_measure",
    "end_beat",
    "length_in_measures",
    "comments",
)
"""Fields of a TiLiA hierarchy component. All but the measure and beat columns are copied unchanged."""

METRIC_COLUMNS = ("start_measure", "start_beat", "end_measure", "end_beat", "length_in_measures")
"""Columns of a hierarchy component that are recomputed from the beat grid if the piece has one."""

POINT_COLUMNS = ("time", "measure", "beat", "measure_index")
"""Columns of marker and beat rows."""

LABEL_COLUMNS = (
    "name",
    "form_label",
    "placeholder",
    "function",
    "type",
    "material",
    "certainty",
    "combinator",
)
"""Columns derived from the parsed label. They stay empty for a label that does not parse."""

ID_COLUMNS = (
    "corpus",
    "piece",
    "kind",
    "timeline",
    "level",
    "nth_on_level",
    "interpretation",
    "alternative",
    "component_id",
)
"""Identification columns. Together with ``time``, all but ``kind``, ``alternative`` and ``component_id`` form the
primary key. ``component_id`` stays empty until TiLiA's JSON exports contain the components' identifiers."""

COLUMNS = (
    ID_COLUMNS
    + tuple(column for column in TILIA_COLUMNS if column != "comments")
    + POINT_COLUMNS
    + ("comments", "label")
    + LABEL_COLUMNS
)
"""All columns of the table, in the order of the fields in the Table Schema."""

TIMELINE_SELECTIONS = ("form", "cadences", "measures")
"""The timelines that the table can hold: ``form`` selects all hierarchy timelines, ``cadences`` the marker
timelines whose name starts with ``Cadences``, and ``measures`` the beat timelines."""

CADENCES_PREFIX = "Cadences"
ALTERNATIVE_REGEX = re.compile(r"\(Alternative(\d*)\)\s*$")


@dataclass(frozen=True)
class LabelError:
    """A hierarchy component whose label does not parse."""

    piece: str
    timeline: str
    level: object
    nth_on_level: int
    label: str
    message: str

    def format(self) -> str:
        """Entry of the label errors file: identification line, then the indented parser message."""
        message = "\n".join(f"    {line}" for line in self.message.splitlines() or [""])
        address = f"level {self.level}, nth_on_level {self.nth_on_level}"
        return f"{self.piece}\t{self.timeline}\t{address}\t{self.label}\n{message}"


def _is_component_list(components: object) -> bool:
    return isinstance(components, list) and all(isinstance(component, dict) for component in components)


def _selection(timeline_props: dict) -> Optional[str]:
    """The entry of :data:`TIMELINE_SELECTIONS` that selects a timeline, or None."""
    kind = kind_to_short(timeline_props.get("kind") or "")
    name = timeline_props.get("name")
    if kind == "hierarchy":
        return "form"
    if kind == "marker" and isinstance(name, str) and name.startswith(CADENCES_PREFIX):
        return "cadences"
    if kind == "beat":
        return "measures"
    return None


@dataclass
class SelectedTimelines:
    """The selected timelines of a TiLiA export, and the beat grid for the positions of its components."""

    timelines: list[tuple[str, dict, list[dict]]]
    """``(selection, timeline_props, components)`` in the order of the export."""
    grid: Optional[BeatGrid] = None
    """The grid of the first beat timeline that can be numbered, selected or not."""
    media_duration: Optional[float] = None
    """The length of the recording in seconds, if the export gives it."""


def _media_duration(media_metadata: object) -> Optional[float]:
    """The length of the recording, which TiLiA exports as ``media length`` in the media metadata."""
    if not isinstance(media_metadata, dict):
        return None
    duration = media_metadata.get("media length")
    return duration if is_number(duration) else None


def load_timelines(json_path: str | Path, timelines: Iterable[str] = TIMELINE_SELECTIONS) -> SelectedTimelines:
    """Return the timelines of a TiLiA export that ``timelines`` selects (see :data:`TIMELINE_SELECTIONS`).

    The list of timelines is empty if the file is not valid JSON, is not a TiLiA export (its first key is not
    ``timelines``), has no selected timeline with components, or has a structure that differs from a TiLiA
    export, for example a ``timelines`` value that is not a list of timeline dicts or a ``components`` value
    that is not a list of component dicts. A beat timeline is selected only if its beats can be numbered
    (see :meth:`BeatGrid.from_timeline`).
    """
    wanted = set(timelines)
    try:
        all_timelines = list(iter_timelines(json_path))
    except (ValueError, TypeError, AttributeError):  # ValueError includes JSON and Unicode decoding errors
        return SelectedTimelines([])
    grid = None
    selected = []
    media_duration = _media_duration(all_timelines[0][1]) if all_timelines else None
    for props, _, components in all_timelines:
        selection = _selection(props)
        if selection is None:
            continue
        if selection == "measures":
            beat_grid = BeatGrid.from_timeline(props, components, media_duration)
            if beat_grid is None:
                continue
            if grid is None:
                grid = beat_grid
        elif not _is_component_list(components):
            if selection in wanted:
                return SelectedTimelines([])
            continue
        if selection in wanted:
            selected.append((selection, props, components))
    return SelectedTimelines(selected, grid, media_duration)


def _component_sort_key(component: dict) -> tuple[float, float]:
    start = component.get("start")
    level = component.get("level")
    return (math.inf if start is None else start, -(0 if level is None else level))


def sort_components(components: list[dict]) -> list[dict]:
    """Sort hierarchy components by ``start``, and components with the same ``start`` by ``level``, highest first.

    A component therefore comes before the components it contains. The sort is stable. It uses seconds because
    a repeated passage plays the same measures a second time.
    """
    return sorted(components, key=_component_sort_key)


def number_components_on_level(components: list[dict]) -> list[int]:
    """``nth_on_level`` for each of the sorted ``components``: the number of components of the same
    ``level`` that precede it."""
    counts: dict = {}
    numbers = []
    for component in components:
        level = component.get("level")
        numbers.append(counts.get(level, 0))
        counts[level] = numbers[-1] + 1
    return numbers


def _cell(value) -> object:
    """Missing values become empty strings, and lists (``length_in_measures``) their ``str()``."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple, dict)):
        return str(value)
    return value


def form_label_columns(form_label: FormLabel | PlaceholderLabel) -> dict[str, str]:
    """The columns ``form_label`` to ``combinator`` for one form label."""
    is_placeholder = isinstance(form_label, PlaceholderLabel)
    formal_type = getattr(form_label, "type", None)
    material = form_label.material
    if getattr(form_label, "crossing_rightward", False):
        combinator = "/"
    elif getattr(form_label, "transforming_rightward", False):
        combinator = ">"
    else:
        combinator = ""
    return {
        "form_label": str(form_label),
        "placeholder": form_label.name.alias if is_placeholder else "",
        "function": "" if is_placeholder else form_label.function.to_label(),
        "type": formal_type.to_label() if formal_type is not None else "",
        "material": material.to_label() if material is not None else "",
        "certainty": "" if is_placeholder else form_label.certainty.name,
        "combinator": combinator,
    }


def metric_columns(component: dict, grid: BeatGrid) -> dict:
    """The columns :data:`METRIC_COLUMNS` of a hierarchy component, computed from the beat grid with TiLiA's rules.

    The rules are those of TiLiA 0.7.7 (see :meth:`BeatGrid.hierarchy_position`). The values of an export by
    TiLiA 0.7.7 therefore stay unchanged. The values of an earlier export change where that export numbered the
    beats wrongly or computed the end with an earlier rule. A component without numeric ``start`` and ``end``
    keeps TiLiA's values.
    """
    start, end = component.get("start"), component.get("end")
    if not (is_number(start) and is_number(end)):
        return {column: _cell(component.get(column)) for column in METRIC_COLUMNS}
    start_measure, start_beat, end_measure, end_beat, length = grid.hierarchy_position(start, end)
    return {
        "start_measure": start_measure,
        "start_beat": start_beat,
        "end_measure": end_measure,
        "end_beat": end_beat,
        "length_in_measures": str(list(length)),
    }


def _empty_row() -> dict:
    return {column: "" for column in COLUMNS}


def timeline_rows(
    components: list[dict],
    corpus: str,
    piece: str,
    timeline: str,
    grid: Optional[BeatGrid] = None,
) -> tuple[list[dict], list[LabelError]]:
    """Rows and label errors for the components of one hierarchy timeline.

    With a beat ``grid``, the columns :data:`METRIC_COLUMNS` are recomputed (see :func:`metric_columns`).
    """
    rows: list[dict] = []
    errors: list[LabelError] = []
    empty_label_columns = {column: "" for column in LABEL_COLUMNS}
    sorted_components = sort_components(components)
    for nth_on_level, component in zip(number_components_on_level(sorted_components), sorted_components):
        label = _cell(component.get("label"))
        level = _cell(component.get("level"))
        address = {"piece": piece, "timeline": timeline, "level": level, "nth_on_level": nth_on_level}
        component_columns = {**_empty_row(), "corpus": corpus, "kind": "hierarchy", **address}
        component_columns.update({column: _cell(component.get(column)) for column in TILIA_COLUMNS})
        if grid is not None:
            component_columns.update(metric_columns(component, grid))
        component_columns["label"] = label
        if not str(label).strip():
            # The parser reads an empty string as a file name, so empty labels are not passed to it.
            errors.append(LabelError(**address, label=str(label), message="empty label"))
            rows.append({**component_columns, "interpretation": 0, **empty_label_columns})
            continue
        try:
            annotation = AnnotationLabel.from_string(str(label))
        except Exception as e:
            errors.append(LabelError(**address, label=str(label), message=str(e)))
            rows.append({**component_columns, "interpretation": 0, **empty_label_columns})
            continue
        name = annotation.name or ""
        if not annotation.form_labels:
            rows.append({**component_columns, "interpretation": 0, **empty_label_columns, "name": name})
            continue
        for interpretation, form_label in enumerate(annotation.form_labels):
            rows.append(
                {**component_columns, "interpretation": interpretation, "name": name, **form_label_columns(form_label)}
            )
    return rows, errors


def alternative_number(timeline: str) -> int:
    """The number of an alternative timeline: 0 for ``Cadences``, 1 for ``Cadences (Alternative)``, 2 for
    ``Cadences (Alternative2)``, and so on."""
    match = ALTERNATIVE_REGEX.search(timeline)
    if match is None:
        return 0
    return int(match.group(1)) if match.group(1) else 1


def _time_sort_key(component: dict) -> float:
    time = component.get("time")
    return time if is_number(time) else math.inf


def _point_columns(time: object, grid: Optional[BeatGrid]) -> dict:
    if grid is None or not is_number(time):
        return {"time": _cell(time)}
    measure, beat, measure_index = grid.position(time)
    return {"time": time, "measure": measure, "beat": beat, "measure_index": measure_index}


def marker_rows(components: list[dict], corpus: str, piece: str, timeline: str, grid: Optional[BeatGrid]) -> list[dict]:
    """Rows for the markers of one marker timeline, in order of time. Their labels are not parsed.

    ``alternative`` holds the number of the alternative timeline (:func:`alternative_number`).

    ``measure``, ``beat`` and ``measure_index`` come from the beat grid (:meth:`BeatGrid.position`) and stay
    empty if the piece has none.
    """
    base = {**_empty_row(), "corpus": corpus, "piece": piece, "kind": "marker", "timeline": timeline}
    base["alternative"] = alternative_number(timeline)
    rows = []
    for component in sorted(components, key=_time_sort_key):
        row = {**base, **_point_columns(component.get("time"), grid)}
        row["comments"] = _cell(component.get("comments"))
        row["label"] = _cell(component.get("label"))
        rows.append(row)
    return rows


def beat_rows(grid: BeatGrid, corpus: str, piece: str, timeline: str) -> list[dict]:
    """Rows for the beats of one beat timeline, in order of time."""
    base = {**_empty_row(), "corpus": corpus, "piece": piece, "kind": "beat", "timeline": timeline}
    return [
        {**base, "time": beat.time, "measure": beat.measure, "beat": beat.beat, "measure_index": beat.measure_index}
        for beat in grid.beats
    ]


def form_label_table(
    json_path: str | Path,
    corpus: str,
    piece: Optional[str] = None,
    timelines: Iterable[str] = TIMELINE_SELECTIONS,
) -> Optional[tuple[pd.DataFrame, list[LabelError]]]:
    """Build the form label table for one TiLiA JSON export.

    Args:
        json_path: The TiLiA JSON export.
        corpus: Value of the ``corpus`` column.
        piece: Value of the ``piece`` column. Defaults to the file name without its extension.
        timelines: The timelines to include, from :data:`TIMELINE_SELECTIONS`. Default: all of them.

    Returns:
        The table and the list of hierarchy components whose label does not parse, or None if the file is not
        a TiLiA export with a selected timeline.
    """
    loaded = load_timelines(json_path, timelines)
    if not loaded.timelines:
        return None
    if piece is None:
        piece = Path(json_path).stem
    rows: list[dict] = []
    errors: list[LabelError] = []
    for selection, timeline_props, components in loaded.timelines:
        timeline_name = _cell(timeline_props.get("name"))
        if selection == "form":
            timeline_rows_, timeline_errors = timeline_rows(
                components, corpus=corpus, piece=piece, timeline=timeline_name, grid=loaded.grid
            )
            rows.extend(timeline_rows_)
            errors.extend(timeline_errors)
        elif selection == "cadences":
            rows.extend(marker_rows(components, corpus, piece, timeline_name, loaded.grid))
        else:
            beat_grid = BeatGrid.from_timeline(timeline_props, components, loaded.media_duration)
            rows.extend(beat_rows(beat_grid, corpus, piece, timeline_name))
    return pd.DataFrame(rows, columns=list(COLUMNS)), errors


def concat_tables(tables: list[pd.DataFrame]) -> pd.DataFrame:
    """Concatenate form label tables with a fresh index."""
    return pd.concat(tables, ignore_index=True)


def label_errors_header() -> str:
    return (
        f"Labels that do not parse under the musicalform grammar (musicalform {__version__}). "
        'To reproduce a single error: musicalform validate -e "<label>"'
    )


def write_label_errors(errors: list[LabelError], errors_file: str | Path, verbose: bool = False) -> bool:
    """Write the label errors file, or remove an existing one if ``errors`` is empty.

    Args:
        errors: The components whose label does not parse.
        errors_file: Path of the label errors file.
        verbose: Also print each entry to the console.

    Returns:
        True if the file was written.
    """
    errors_file = Path(errors_file)
    if not errors:
        if errors_file.is_file():
            errors_file.unlink()
        return False
    entries = [error.format() for error in errors]
    errors_file.parent.mkdir(parents=True, exist_ok=True)
    with open(errors_file, "w", encoding="utf-8", newline="\n") as f:
        f.write(label_errors_header() + "\n")
        f.write("\n".join(entries) + "\n")
    if verbose:
        for entry in entries:
            print(entry)
    return True
