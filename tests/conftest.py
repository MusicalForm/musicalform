import json
from pathlib import Path

import pytest


def make_component(label, start, end, level=1, **kwargs):
    """A TiLiA hierarchy component with the fields of a TiLiA export."""
    component = {
        "comments": "",
        "end": end,
        "end_beat": 1,
        "end_measure": 2,
        "formal_function": "",
        "formal_type": "",
        "kind": "HIERARCHY",
        "label": label,
        "length": end - start,
        "length_in_measures": [1, 0],
        "level": level,
        "post_end": end,
        "pre_start": start,
        "start": start,
        "start_beat": 1,
        "start_measure": 1,
    }
    component.update(kwargs)
    return component


def write_tilia_json(path, timelines, media_metadata=None, extra_timelines=()):
    """Write a TiLiA export. ``timelines`` maps a hierarchy timeline's name to its components.

    ``extra_timelines`` are further timeline dicts, such as those of :func:`marker_timeline` and
    :func:`beat_timeline`, appended after the hierarchy timelines.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "timelines": [
            {"kind": "Hierarchy", "name": name, "height": 220, "is_visible": True, "ordinal": i, "components": comps}
            for i, (name, comps) in enumerate(timelines.items(), 1)
        ]
        + list(extra_timelines),
        "media_metadata": media_metadata or {"title": "Test piece"},
        "media_path": "",
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def marker_timeline(name, markers):
    """A marker timeline. ``markers`` are ``(time, label)`` or ``(time, label, comments)`` tuples."""
    components = []
    for marker in markers:
        time, label, comments = (marker + ("",))[:3]
        components.append(
            {"time": time, "comments": comments, "label": label, "measure": 1, "beat": 1, "kind": "MARKER"}
        )
    return {"kind": "Marker", "name": name, "height": 30, "is_visible": True, "components": components}


def beat_timeline(times, beats_in_measure, measure_numbers, beat_pattern=None, numbers=None):
    """A beat timeline named Measures with the given layout.

    The components' own ``measure`` and ``beat`` follow the layout, unless ``numbers`` gives them as a list of
    ``(measure, beat)`` pairs, for example to reproduce TiLiA's misnumbering of the final measure.
    """
    if numbers is None:
        numbers = [(m, b) for n, m in zip(beats_in_measure, measure_numbers) for b in range(1, n + 1)]
    components = [{"time": t, "measure": m, "beat": b, "kind": "BEAT"} for t, (m, b) in zip(times, numbers)]
    return {
        "kind": "Beat",
        "name": "Measures",
        "beat_pattern": beat_pattern or [max(beats_in_measure)],
        "measure_numbers": measure_numbers,
        "beats_in_measure": beats_in_measure,
        "height": 35,
        "is_visible": True,
        "components": components,
    }


@pytest.fixture
def tilia_json():
    return write_tilia_json


@pytest.fixture
def component():
    return make_component
