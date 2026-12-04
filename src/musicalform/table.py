"""The form label table: one row per form label of the hierarchy components in TiLiA JSON exports.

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
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import pandas as pd

from musicalform import __version__
from musicalform.core import AnnotationLabel, FormLabel, PlaceholderLabel
from musicalform.tilia import iter_timelines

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
"""Fields of a TiLiA hierarchy component that are copied into the table unchanged."""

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

ID_COLUMNS = ("corpus", "piece", "timeline", "level", "nth_on_level", "interpretation", "component_id")
"""Identification columns. All but ``component_id`` form the primary key; ``component_id`` stays empty
until TiLiA's JSON exports contain the components' identifiers."""

COLUMNS = ID_COLUMNS + TILIA_COLUMNS + ("label",) + LABEL_COLUMNS
"""All columns of the table, in the order of the fields in the Table Schema."""

HIERARCHY_KINDS = ["HIERARCHY_TIMELINE"]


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


def load_hierarchy_timelines(json_path: str | Path) -> list[tuple[dict, list[dict]]]:
    """Return ``(timeline_props, components)`` for each hierarchy timeline of a TiLiA export.

    The list is empty if the file is not valid JSON, is not a TiLiA export (its first key is not
    ``timelines``), has no hierarchy timeline with components, or has a structure that differs from
    a TiLiA export, for example a ``timelines`` value that is not a list of timeline dicts or a
    ``components`` value that is not a list of component dicts.
    """
    try:
        timelines = [(props, components) for props, _, components in iter_timelines(json_path, kinds=HIERARCHY_KINDS)]
    except (ValueError, TypeError, AttributeError):  # ValueError includes JSON and Unicode decoding errors
        return []
    for _, components in timelines:
        if not isinstance(components, list) or not all(isinstance(component, dict) for component in components):
            return []
    return timelines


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


def timeline_rows(
    components: list[dict],
    corpus: str,
    piece: str,
    timeline: str,
) -> tuple[list[dict], list[LabelError]]:
    """Rows and label errors for the components of one hierarchy timeline."""
    rows: list[dict] = []
    errors: list[LabelError] = []
    empty_label_columns = {column: "" for column in LABEL_COLUMNS}
    sorted_components = sort_components(components)
    for nth_on_level, component in zip(number_components_on_level(sorted_components), sorted_components):
        label = _cell(component.get("label"))
        level = _cell(component.get("level"))
        address = {"piece": piece, "timeline": timeline, "level": level, "nth_on_level": nth_on_level}
        component_columns = {"corpus": corpus, **address, "component_id": ""}
        component_columns.update({column: _cell(component.get(column)) for column in TILIA_COLUMNS})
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


def form_label_table(
    json_path: str | Path,
    corpus: str,
    piece: Optional[str] = None,
) -> Optional[tuple[pd.DataFrame, list[LabelError]]]:
    """Build the form label table for one TiLiA JSON export.

    Args:
        json_path: The TiLiA JSON export.
        corpus: Value of the ``corpus`` column.
        piece: Value of the ``piece`` column. Defaults to the file name without its extension.

    Returns:
        The table and the list of components whose label does not parse, or None if the file is not a
        TiLiA export with a hierarchy timeline.
    """
    timelines = load_hierarchy_timelines(json_path)
    if not timelines:
        return None
    if piece is None:
        piece = Path(json_path).stem
    rows: list[dict] = []
    errors: list[LabelError] = []
    for timeline_props, components in timelines:
        timeline_name = _cell(timeline_props.get("name"))
        timeline_rows_, timeline_errors = timeline_rows(components, corpus=corpus, piece=piece, timeline=timeline_name)
        rows.extend(timeline_rows_)
        errors.extend(timeline_errors)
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
