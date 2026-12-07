"""Parsing TiLiA JSON exports into per-timeline DataFrames and writing them
back out as TiLiA-importable CSV files.

The shapes produced here mirror what `processing.tta.parsing.parse_tilia_json`
(deprecated) produces, but built directly from the JSON without that
dependency. Each row in a per-timeline DataFrame is a component; the parent
timeline's `name` is injected as a column on every row, which TiLiA's CSV
import expects.
"""

from __future__ import annotations

import bisect
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator, Optional

import pandas as pd

TYPE2COLUMNS: dict[str, list[str]] = {
    "beat": [
        "name",
        "time",
        "is_first_in_measure",
        "measure",
        "beat",
    ],
    "harmony": [
        "name",
        "time",
        "measure",
        "beat",
        "harmony_or_key",
        "level",
        "step",
        "accidental",
        "quality",
        "type",
        "inversion",
        "applied_to",
        "display_mode",
        "custom_text",
        "custom_text_font_type",
        "comments",
    ],
    "hierarchy": [
        "name",
        "start",
        "end",
        "start_measure",
        "end_measure",
        "level",
        "pre_start",
        "post_end",
        "label",
        "comments",
        "formal_function",
        "formal_type",
    ],
    "marker": [
        "name",
        "time",
        "measure",
        "label",
        "comments",
    ],
    "pdf": [
        "name",
        "time",
        "measure",
        "page_number",
    ],
}


TILIA_COLUMN_DTYPES: dict[str, str | type] = {
    "time": float,
    "level": "Int64",
    "measure": "Int64",
    "beat": "Int64",
    "start_beat": "Int64",
    "end_beat": "Int64",
    "start_measure": "Int64",
    "end_measure": "Int64",
    "page_number": "Int64",
    "label": "string",
    "comments": "string",
}


def update_dtypes(df: pd.DataFrame) -> pd.DataFrame:
    dtypes = {col: dtype for col, dtype in TILIA_COLUMN_DTYPES.items() if col in df.columns}
    return df.astype(dtypes) if dtypes else df


def is_valid_tilia_json(data: object) -> bool:
    """A TiLiA JSON has 'timelines' as its first top-level key."""
    if not isinstance(data, dict):
        return False
    return next(iter(data), None) == "timelines"


def kind_to_short(kind: str) -> str:
    """`'BEAT_TIMELINE'` -> `'beat'`."""
    return kind.lower().split("_")[0]


def iter_timelines(
    json_path: str | Path,
    *,
    kinds: Optional[Iterable[str]] = None,
) -> Iterator[tuple[dict, dict, list[dict]]]:
    """Yield `(timeline_props, media_metadata, components)` for every timeline
    in `json_path` whose `kind` is in `kinds` (all kinds if `kinds is None`).

    `components` is the timeline's list of component dicts as stored in the JSON;
    `timeline_props` is the timeline dict without its `components` field. Timelines
    with no components are skipped. A file that is not a TiLiA export yields nothing.
    """
    json_path = Path(json_path)
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not is_valid_tilia_json(data):
        return

    media_metadata = data.get("media_metadata", {}) or {}
    # Compare short forms so that e.g. 'HIERARCHY_TIMELINE' also matches 'Hierarchy'.
    kind_filter = {kind_to_short(k) for k in kinds} if kinds is not None else None

    for tl in data.get("timelines", []) or []:
        kind = tl.get("kind")
        if kind_filter is not None and kind_to_short(kind or "") not in kind_filter:
            continue
        components = tl.get("components", []) or []
        if not components:
            continue
        tl_props = {k: v for k, v in tl.items() if k != "components"}
        yield tl_props, media_metadata, components


def iter_timeline_components(
    json_path: str | Path,
    *,
    kinds: Optional[Iterable[str]] = None,
) -> Iterator[tuple[dict, dict, pd.DataFrame]]:
    """Yield `(timeline_props, media_metadata, components_df)` for every timeline
    in `json_path` whose `kind` is in `kinds` (all kinds if `kinds is None`).

    `components_df` is `pd.json_normalize`'d component records; `timeline_props`
    is the timeline dict without its `components` field. Timelines with no
    components are skipped.
    """
    for tl_props, media_metadata, components in iter_timelines(json_path, kinds=kinds):
        yield tl_props, media_metadata, pd.json_normalize(components)


def _prepare_import_df(
    df: pd.DataFrame,
    tl_props: dict,
    kind_short: str,
    *,
    only_import_columns: bool,
) -> pd.DataFrame:
    """Bring a per-timeline component DataFrame into TiLiA-import shape.

    Injects the timeline's `name`, renames the component-level `kind` to
    `component`, derives `is_first_in_measure` for beat timelines, applies dtypes,
    and (optionally) filters to `TYPE2COLUMNS[kind_short]`.
    """
    if "kind" in df.columns:
        if kind_short == "harmony":
            df = df.rename(columns={"kind": "harmony_or_key"})
            df["harmony_or_key"] = df["harmony_or_key"].str.lower().replace({"mode": "key"})
        else:
            df = df.rename(columns={"kind": "component"})
    df["name"] = tl_props.get("name")

    if kind_short == "beat" and "beat" in df.columns:
        is_first = (df["beat"] == 1).map({True: "true", False: "false"}).rename("is_first_in_measure")
        df = pd.concat([df, is_first], axis=1)
        if "measure" in df.columns:
            df = df.dropna(subset="measure")

    df = update_dtypes(df)

    if only_import_columns:
        if kind_short in TYPE2COLUMNS:
            columns = TYPE2COLUMNS[kind_short]
            for col in columns:
                if col not in df.columns:
                    df[col] = pd.NA
            df = df[columns]
        else:
            df = df.dropna(axis=1, how="all")
    else:
        df = df.dropna(axis=1, how="all")

    return df


def parse_tilia_json(
    json_path: str | Path,
    *,
    kinds: Optional[Iterable[str]] = None,
    only_import_columns: bool = True,
) -> dict[str, list[pd.DataFrame]]:
    """Parse a TiLiA JSON export into per-kind, per-timeline DataFrames.

    Returns a `{kind_short: [df, df, ...]}` mapping where `kind_short` is e.g.
    `'beat'` for `'BEAT_TIMELINE'` and the list contains one DataFrame per
    timeline of that kind, in TiLiA-import-ready shape. Timelines without
    components are skipped; if `kinds` is given, only those JSON kind strings
    (e.g. `'HIERARCHY_TIMELINE'`) are returned.
    """
    result: dict[str, list[pd.DataFrame]] = defaultdict(list)
    for tl_props, _, df in iter_timeline_components(json_path, kinds=kinds):
        kind_short = kind_to_short(tl_props.get("kind", ""))
        prepared = _prepare_import_df(df, tl_props, kind_short, only_import_columns=only_import_columns)
        result[kind_short].append(prepared)
    return dict(result)


def _store_csv(df: pd.DataFrame, stem: str, suffix: str, out_folder: Optional[str | Path]) -> Path:
    csv_name = f"{stem}.{suffix}.csv"
    csv_path = Path(out_folder) / csv_name if out_folder else Path(csv_name)
    df.to_csv(csv_path, index=False)
    print(f"Wrote {csv_path}")
    return csv_path


def export_timelines_to_csv(
    kind2dfs: dict[str, list[pd.DataFrame]],
    stem: str,
    out_folder: Optional[str | Path] = None,
) -> list[Path]:
    """Write one CSV per timeline.

    Single timeline of a kind -> `{stem}.{kind}.csv`.
    Multiple timelines of the same kind -> `{stem}.{kind}1.csv`, `{stem}.{kind}2.csv`, ...
    Returns the list of written paths.
    """
    written: list[Path] = []
    for kind_short, dfs in kind2dfs.items():
        if len(dfs) == 1:
            written.append(_store_csv(dfs[0], stem, kind_short, out_folder))
            name = dfs[0]["name"].iloc[0] if "name" in dfs[0].columns and len(dfs[0]) else None
            if name is not None:
                print(name)
        else:
            for i, df in enumerate(dfs, 1):
                suffix = f"{kind_short}{i}"
                written.append(_store_csv(df, stem, suffix, out_folder))
                name = df["name"].iloc[0] if "name" in df.columns and len(df) else None
                if name is not None:
                    print(f"{suffix}: {name}")
    return written


# ---------------------------------------------------------------------------
# Beat grid
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GridBeat:
    """One beat of a beat timeline with its position in the score."""

    time: float
    measure: int
    """The measure number."""
    beat: int
    """The beat number as in a full measure. In an incomplete first measure, a one-beat pickup in 3/4 is beat 3."""
    measure_index: int
    """The 1-based position of the measure in playing order. Repeated measures are counted again."""
    tilia_beat: int
    """The beat number as TiLiA counts it: the position within the measure, from 1."""
    measure_beat_count: int
    """The number of beats of the measure, which TiLiA uses to subtract metric positions."""


@dataclass(frozen=True)
class MetricPosition:
    """A measure number and a beat number as TiLiA computes them (``tilia.timelines.base.metric_position``)."""

    measure: int
    beat: int
    measure_beat_count: int

    def __sub__(self, other: "MetricPosition") -> tuple[int, int]:
        """``(measures, beats)`` from ``other`` to this position.

        The measure numbers and the beat numbers are subtracted. If the beat difference is negative, one measure
        is borrowed, which counts as many beats as the longer of the two measures.
        """
        measures = self.measure - other.measure
        beats = self.beat - other.beat
        if beats < 0:
            measures -= 1
            beats = max(self.measure_beat_count, other.measure_beat_count) + beats
        return measures, beats


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def is_number(value: object) -> bool:
    """True for an int or a float, False for a bool."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _is_int_list(value: object) -> bool:
    return isinstance(value, list) and len(value) > 0 and all(_is_int(v) for v in value)


def _nearest_index(times: list[float], time: float) -> int:
    """The index of the time in ``times`` nearest to ``time``, the earlier one on ties."""
    i = bisect.bisect_right(times, time)
    if i == 0:
        return 0
    if i == len(times):
        return len(times) - 1
    if abs(time - times[i - 1]) <= abs(time - times[i]):
        return i - 1
    return i


class BeatGrid:
    """The beats of a TiLiA beat timeline, numbered from the timeline's layout.

    Measure and beat numbers come from the layout (``beats_in_measure`` and ``measure_numbers``), because
    TiLiA exports before version 0.7.7 number the last beats of the final measure wrongly: the BWV 1007
    Prelude ends with the beats ``42, 2`` three times instead of 42.2, 42.3 and 42.4. If the layout's
    number of beats differs from the number of beats, the beats' own ``measure`` and ``beat`` are used.

    :meth:`hierarchy_position` computes the measure and beat columns of a hierarchy component with the rules
    of TiLiA 0.7.7, and :meth:`position` the position of a point in time, such as a marker.
    """

    def __init__(
        self,
        beats: list[GridBeat],
        beat_pattern: Optional[list[int]] = None,
        media_duration: Optional[float] = None,
    ):
        self.beats = beats
        self.times = [beat.time for beat in beats]
        self.beat_pattern = beat_pattern or []
        self.media_duration = media_duration
        self.measure_beat_counts = [beat.measure_beat_count for beat in beats if beat.tilia_beat == 1]
        self.measure_count = beats[-1].measure_index
        self.measure_starts = [
            i for i, beat in enumerate(beats) if i == 0 or beat.measure_index != beats[i - 1].measure_index
        ]

    @classmethod
    def from_timeline(
        cls, timeline_props: dict, components: list[dict], media_duration: Optional[float] = None
    ) -> Optional["BeatGrid"]:
        """The grid of a beat timeline, or None if its beats have no times or cannot be numbered.

        ``media_duration`` is the length of the recording in seconds. TiLiA uses it to end the last beat.
        """
        if not isinstance(components, list) or not all(isinstance(c, dict) for c in components):
            return None
        components = sorted((c for c in components if is_number(c.get("time"))), key=lambda c: c["time"])
        if not components:
            return None
        beats_in_measure = timeline_props.get("beats_in_measure")
        measure_numbers = timeline_props.get("measure_numbers")
        if (
            _is_int_list(beats_in_measure)
            and _is_int_list(measure_numbers)
            and len(beats_in_measure) == len(measure_numbers)
            and sum(beats_in_measure) == len(components)
        ):
            # (measure number, beat number within the measure, measure index) for each beat
            layout = [
                (number, position, index)
                for index, (count, number) in enumerate(zip(beats_in_measure, measure_numbers), 1)
                for position in range(1, count + 1)
            ]
        elif all(_is_int(c.get("measure")) and _is_int(c.get("beat")) for c in components):
            layout = []
            for c in components:
                new_measure = not layout or c["measure"] != layout[-1][0] or c["beat"] <= layout[-1][1]
                index = (layout[-1][2] if layout else 0) + (1 if new_measure else 0)
                layout.append((c["measure"], c["beat"], index))
        else:
            return None
        counts = Counter(index for _, _, index in layout)
        # The full measure has the most common number of beats.
        full = Counter(counts[index] for index in sorted(counts)).most_common(1)[0][0]
        pickup = max(full - counts[1], 0)
        beats = [
            GridBeat(
                time=c["time"],
                measure=measure,
                beat=position + (pickup if index == 1 else 0),
                measure_index=index,
                tilia_beat=position,
                measure_beat_count=counts[index],
            )
            for c, (measure, position, index) in zip(components, layout)
        ]
        beat_pattern = timeline_props.get("beat_pattern")
        media_duration = media_duration if is_number(media_duration) else None
        return cls(beats, beat_pattern if _is_int_list(beat_pattern) else None, media_duration)

    # --- points in time --------------------------------------------------------------------------

    def position(self, time: float) -> tuple[int, int | float, int]:
        """``(measure, beat, measure_index)`` of a point in time, such as a marker.

        The position is that of the beat at or before ``time``. A time less than a tenth of a beat before or
        after a beat counts as on that beat. Between two beats, the beat is fractional, for example 2.5 halfway
        between beats 2 and 3, rounded to 2 decimals. Times before the first beat get the first beat, and times after
        the last beat the last beat.
        """
        times = self.times
        i = bisect.bisect_right(times, time) - 1
        if i + 1 < len(times):
            beat_length = times[i + 1] - times[i] if i >= 0 else (times[1] - times[0] if len(times) > 1 else 0.0)
            if time > times[i + 1] - 0.1 * beat_length:
                i += 1
        if i < 0:
            first = self.beats[0]
            return first.measure, first.beat, first.measure_index
        beat = self.beats[i]
        number: int | float = beat.beat
        if time > times[i] and i + 1 < len(times):
            fraction = (time - times[i]) / (times[i + 1] - times[i])
            if fraction >= 0.1:
                number = round(beat.beat + fraction, 2)
        return beat.measure, number, beat.measure_index

    # --- hierarchy components, as TiLiA 0.7.7 computes them -----------------------------------------

    def _metric_position(self, index: int) -> MetricPosition:
        beat = self.beats[index]
        return MetricPosition(beat.measure, beat.tilia_beat, beat.measure_beat_count)

    def _measure_end(self, measure_index: int) -> Optional[float]:
        """The start of the next measure (0-based ``measure_index``). The last beat lasts as long as the gap
        before it, but no longer than the recording, and it ends no earlier than it starts."""
        if measure_index + 1 < self.measure_count:
            return self.times[self.measure_starts[measure_index + 1]]
        if len(self.times) < 2:
            return None
        last_beat = self.times[-1]
        end = last_beat + (last_beat - self.times[-2])
        if self.media_duration is not None:
            end = min(end, self.media_duration)
        return max(last_beat, end)

    def _nearest_beat_end_index(self, time: float) -> int:
        """The number of beats that end at or before the beat boundary nearest to ``time``. The boundaries are
        the beats and the end of the last beat."""
        times = list(self.times)
        last_end = self._measure_end(self.measure_count - 1)
        if last_end is None:
            last_end = max(times[0], self.media_duration if self.media_duration is not None else times[0])
        if last_end > times[-1]:
            times.append(last_end)
        return _nearest_index(times, time)

    def _expected_beats_in_last_measure(self) -> int:
        if not self.beat_pattern:
            return 0
        return self.beat_pattern[(self.measure_count % len(self.beat_pattern)) - 1]

    def _end_of_last_beat(self) -> tuple[int, int, int]:
        """0-based measure index, 0-based beat index and beat count of the point where the last beat ends."""
        last = self.beats[-1]
        measure_index, index_in_measure = last.measure_index - 1, last.tilia_beat - 1
        beat_count = last.measure_beat_count
        if measure_index == self.measure_count - 1:
            beat_count = max(beat_count, self._expected_beats_in_last_measure())
        if index_in_measure + 1 < beat_count:
            return measure_index, index_in_measure + 1, beat_count
        return measure_index + 1, 0, beat_count

    def _end_metric_position(self, end: float, start: float) -> MetricPosition:
        """Where a component from ``start`` to ``end`` ends: where the last beat before ``end`` ends.

        A component that ends at a repeat sign after measure 16 ends at 17.1, as does one that ends on the
        downbeat of measure 17. A component too short to reach past the beat boundary nearest to its start ends
        where it starts.
        """
        index = self._nearest_beat_end_index(end)
        start_index = _nearest_index(self.times, start)
        if index <= self._nearest_beat_end_index(start):
            return self._metric_position(start_index)
        previous = self._metric_position(index - 1)
        if index < len(self.beats):
            position = self._metric_position(index)
            if position.beat > 1 or position.measure > previous.measure:
                return position
        else:
            _, index_in_measure, beat_count = self._end_of_last_beat()
            if index_in_measure:
                return MetricPosition(previous.measure, index_in_measure + 1, beat_count)
        return MetricPosition(previous.measure + 1, 1, previous.measure_beat_count)

    def _unfolded_position(self, beat_end_index: int) -> MetricPosition:
        """The position after ``beat_end_index`` beats, with the measures numbered in playing order."""
        if beat_end_index == len(self.beats):
            measure_index, index_in_measure, beat_count = self._end_of_last_beat()
            return MetricPosition(measure_index + 1, index_in_measure + 1, beat_count)
        beat = self.beats[beat_end_index]
        return MetricPosition(beat.measure_index, beat.tilia_beat, beat.measure_beat_count)

    def _metric_interval(self, start: float, end: float) -> tuple[int, int]:
        """``(measures, beats)`` from the beat nearest to ``start`` to the beat boundary nearest to ``end``,
        counted along the grid in playing order."""
        start_index = _nearest_index(self.times, start)
        end_index = self._nearest_beat_end_index(end)
        if end_index <= self._nearest_beat_end_index(start):
            end_index = start_index
        return self._unfolded_position(end_index) - self._unfolded_position(start_index)

    def hierarchy_position(self, start: float, end: float) -> tuple[int, int, int, int, tuple[int, int]]:
        """``(start_measure, start_beat, end_measure, end_beat, length_in_measures)`` of a hierarchy component.

        The rules are those of TiLiA 0.7.7 (``BeatTimeline.get_end_metric_position`` and
        ``get_metric_interval``). The start is the nearest beat, the earlier one of two equally near beats.
        The end is where the last beat inside the component ends, so a component that ends at a repeat sign
        ends on the downbeat of the following measure number. The length counts measures and beats along
        the grid in playing order. Beat numbers count from the first beat of the measure, also in a pickup.
        """
        start_position = self._metric_position(_nearest_index(self.times, start))
        end_position = self._end_metric_position(end, start)
        return (
            start_position.measure,
            start_position.beat,
            end_position.measure,
            end_position.beat,
            self._metric_interval(start, end),
        )
