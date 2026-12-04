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


def write_tilia_json(path, timelines, media_metadata=None):
    """Write a TiLiA export. ``timelines`` maps a hierarchy timeline's name to its components."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "timelines": [
            {"kind": "Hierarchy", "name": name, "height": 220, "is_visible": True, "ordinal": i, "components": comps}
            for i, (name, comps) in enumerate(timelines.items(), 1)
        ]
        + [{"kind": "Beat", "name": "Measures", "components": [{"time": 0.0, "measure": 1, "beat": 1}]}],
        "media_metadata": media_metadata or {"title": "Test piece"},
        "media_path": "",
    }
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.fixture
def tilia_json():
    return write_tilia_json


@pytest.fixture
def component():
    return make_component
