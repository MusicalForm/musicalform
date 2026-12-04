import json
import sys
import zipfile

import frictionless
import pandas as pd
import pytest

import musicalform.datapackage
from musicalform.cli.main import run

from .conftest import make_component, write_tilia_json

GOOD_COMPONENTS = [
    make_component("bi", 0.0, 2.0),
    make_component("cad - cont", 2.0, 4.0),
    make_component("a: ant", 0.0, 4.0, level=2),
]


def read_table(path, sep="\t"):
    return pd.read_csv(path, sep=sep, keep_default_na=False, dtype=str)


@pytest.fixture
def corpus_dir(tmp_path):
    """A directory with two TiLiA exports in subfolders and two files that are skipped."""
    root = tmp_path / "my_corpus"
    write_tilia_json(root / "a" / "piece1.json", {"Form": GOOD_COMPONENTS})
    write_tilia_json(
        root / "b" / "piece2.json", {"Form": GOOD_COMPONENTS[:1], "Form (Alternative)": GOOD_COMPONENTS[1:]}
    )
    (root / "b" / "other.json").write_text(json.dumps({"name": "not tilia", "timelines": []}), encoding="utf-8")
    (root / "notes.txt").write_text("not json", encoding="utf-8")
    return root


def fake_package(folder, name="corpus"):
    """A datapackage ZIP and descriptor with one fake resource that validates."""
    folder.mkdir(parents=True, exist_ok=True)
    zip_path = folder / f"{name}.zip"
    member = f"{name}.fake.tsv"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(member, "corpus\tpiece\tvalue\ncorpus\tpiece1\t1\n")
    descriptor = {
        "name": name,
        "resources": [
            {
                "name": f"{name}.fake",
                "type": "table",
                "path": zip_path.name,
                "scheme": "file",
                "format": "tsv",
                "mediatype": "text/tsv",
                "compression": "zip",
                "innerpath": member,
                "encoding": "utf-8",
                "dialect": {"csv": {"delimiter": "\t"}},
                "schema": {
                    "fields": [
                        {"name": "corpus", "type": "string"},
                        {"name": "piece", "type": "string"},
                        {"name": "value", "type": "integer"},
                    ]
                },
            }
        ],
        "creator": {"name": "ms3"},
    }
    descriptor_path = folder / f"{name}.datapackage.json"
    descriptor_path.write_text(json.dumps(descriptor, indent=2), encoding="utf-8")
    return zip_path, descriptor_path


# ---------------------------------------------------------------------------
# Output files without -z
# ---------------------------------------------------------------------------


def test_json_without_output(tmp_path, capsys):
    path = write_tilia_json(tmp_path / "folder" / "piece1.json", {"Form": GOOD_COMPONENTS})
    assert run(["extract", "-j", str(path)]) == 0
    folder = path.parent
    table = folder / "piece1.lcma_labels.tsv"
    descriptor = folder / "piece1.lcma_labels.resource.json"
    assert table.is_file() and descriptor.is_file()
    assert sorted(p.name for p in folder.iterdir()) == sorted(
        ["piece1.json", "piece1.lcma_labels.tsv", "piece1.lcma_labels.resource.json"]
    )
    df = read_table(table)
    assert len(df) == 4
    assert set(df.corpus) == {"folder"}
    assert set(df.piece) == {"piece1"}
    resource = json.loads(descriptor.read_text(encoding="utf-8"))
    assert resource["name"] == "piece1.lcma_labels"
    assert resource["path"] == "piece1.lcma_labels.tsv"
    assert "compression" not in resource and "innerpath" not in resource
    assert resource["schema"]["facet"] == "lcma_labels"
    assert resource["creator"]["name"] == "musicalform"
    assert frictionless.validate(str(descriptor)).valid


def test_directory_without_output(corpus_dir, capsys):
    assert run(["extract", "-d", str(corpus_dir), "-v"]) == 0
    out = capsys.readouterr().out
    assert "Skipping" in out and "other.json" in out
    for sub, stem in (("a", "piece1"), ("b", "piece2")):
        assert (corpus_dir / sub / f"{stem}.lcma_labels.tsv").is_file()
        assert (corpus_dir / sub / f"{stem}.lcma_labels.resource.json").is_file()
    df = read_table(corpus_dir / "b" / "piece2.lcma_labels.tsv")
    assert set(df.corpus) == {"my_corpus"}
    assert list(df.timeline.unique()) == ["Form", "Form (Alternative)"]


def test_output_directory(corpus_dir, tmp_path):
    out = tmp_path / "out"
    assert run(["extract", "-d", str(corpus_dir), "-o", str(out)]) == 0
    assert sorted(p.name for p in out.iterdir()) == [
        "piece1.lcma_labels.resource.json",
        "piece1.lcma_labels.tsv",
        "piece2.lcma_labels.resource.json",
        "piece2.lcma_labels.tsv",
    ]


def test_output_directory_with_json(tmp_path):
    path = write_tilia_json(tmp_path / "piece1.json", {"Form": GOOD_COMPONENTS})
    out = tmp_path / "out"
    assert run(["extract", "-j", str(path), "-o", str(out)]) == 0
    assert (out / "piece1.lcma_labels.tsv").is_file()
    assert (out / "piece1.lcma_labels.resource.json").is_file()


@pytest.mark.parametrize("suffix, sep", [(".tsv", "\t"), (".csv", ",")])
def test_output_table_path(corpus_dir, tmp_path, suffix, sep):
    table = tmp_path / "out" / f"all{suffix}"
    assert run(["extract", "-d", str(corpus_dir), "-o", str(table)]) == 0
    descriptor = tmp_path / "out" / "all.resource.json"
    assert sorted(p.name for p in table.parent.iterdir()) == sorted([table.name, descriptor.name])
    df = read_table(table, sep=sep)
    assert len(df) == 8
    assert list(df.piece.unique()) == ["piece1", "piece2"]
    resource = json.loads(descriptor.read_text(encoding="utf-8"))
    assert resource["name"] == "all.lcma_labels"
    assert resource["path"] == table.name
    if suffix == ".csv":
        assert (resource["format"], resource["mediatype"]) == ("csv", "text/csv")
        assert resource["dialect"] == {"csv": {"delimiter": ","}}
    else:
        assert (resource["format"], resource["mediatype"]) == ("tsv", "text/tsv")
    assert frictionless.validate(str(descriptor)).valid


def test_resource_name_made_valid(tmp_path):
    path = write_tilia_json(tmp_path / "D790ländler07.json", {"Form": GOOD_COMPONENTS})
    assert run(["extract", "-j", str(path)]) == 0
    resource = json.loads((tmp_path / "D790ländler07.lcma_labels.resource.json").read_text(encoding="utf-8"))
    assert resource["name"] == "d790l_ndler07.lcma_labels"
    assert resource["path"] == "D790ländler07.lcma_labels.tsv"


# ---------------------------------------------------------------------------
# Errors files and exit status 1
# ---------------------------------------------------------------------------


def test_label_errors_file_and_removal(tmp_path, capsys):
    path = write_tilia_json(
        tmp_path / "piece1.json", {"Form": GOOD_COMPONENTS + [make_component("cad - cnt", 4.0, 6.0)]}
    )
    table = tmp_path / "out" / "all.tsv"
    assert run(["extract", "-j", str(path), "-o", str(table), "-v"]) == 1
    assert "cad - cnt" in capsys.readouterr().out
    label_errors = tmp_path / "out" / "all.lcma_labels.errors"
    lines = label_errors.read_text(encoding="utf-8").splitlines()
    assert lines[1] == "piece1\tForm\tlevel 1, nth_on_level 2\tcad - cnt"
    assert lines[2].startswith("    ")
    assert not (tmp_path / "out" / "all.resource.errors").exists()
    assert len(read_table(table)) == 5

    write_tilia_json(path, {"Form": GOOD_COMPONENTS})
    assert run(["extract", "-j", str(path), "-o", str(table)]) == 0
    assert not label_errors.exists()


def test_schema_errors_file_and_removal(tmp_path):
    path = write_tilia_json(tmp_path / "piece1.json", {"Form": [make_component("bi", 0.0, 2.0, level=1.5)]})
    assert run(["extract", "-j", str(path)]) == 1
    schema_errors = tmp_path / "piece1.lcma_labels.resource.errors"
    text = schema_errors.read_text(encoding="utf-8")
    header = "To reproduce: frictionless validate piece1.lcma_labels.resource.json"
    assert text.startswith(f"{header}\n{'=' * len(header)}\n\n")
    assert "type-error" in text and "'fieldName': 'level'" in text
    assert not (tmp_path / "piece1.lcma_labels.errors").exists()

    write_tilia_json(path, {"Form": GOOD_COMPONENTS})
    assert run(["extract", "-j", str(path)]) == 0
    assert not schema_errors.exists()


def test_schema_errors_only_for_failing_tasks(tmp_path):
    path = write_tilia_json(tmp_path / "piece1.json", {"Form": [make_component("bi", 0.0, 2.0, level=1.5)]})
    assert run(["extract", "-j", str(path)]) == 1
    text = (tmp_path / "piece1.lcma_labels.resource.errors").read_text(encoding="utf-8")
    assert text.count("'valid': False") == 1


# ---------------------------------------------------------------------------
# corpus and piece
# ---------------------------------------------------------------------------


def test_corpus_option_overrides_defaults(corpus_dir, tmp_path):
    table = tmp_path / "all.tsv"
    assert run(["extract", "-d", str(corpus_dir), "-o", str(table), "--corpus", "other"]) == 0
    assert set(read_table(table).corpus) == {"other"}


def test_corpus_from_relative_directory(corpus_dir, tmp_path, monkeypatch):
    monkeypatch.chdir(corpus_dir)
    table = tmp_path / "all.tsv"
    assert run(["extract", "-d", ".", "-o", str(table)]) == 0
    assert set(read_table(table).corpus) == {"my_corpus"}


def test_corpus_from_package_name(corpus_dir, tmp_path):
    zip_path, descriptor_path = fake_package(tmp_path / "release", name="release_name")
    assert run(["extract", "-d", str(corpus_dir), "-z", str(zip_path)]) == 0
    with zipfile.ZipFile(zip_path) as zf:
        df = pd.read_csv(zf.open("release_name.lcma_labels.tsv"), sep="\t", keep_default_na=False, dtype=str)
    assert set(df.corpus) == {"release_name"}


def test_corpus_option_overrides_package_name(corpus_dir, tmp_path):
    zip_path, _ = fake_package(tmp_path / "release")
    assert run(["extract", "-d", str(corpus_dir), "-z", str(zip_path), "--corpus", "other"]) == 0
    with zipfile.ZipFile(zip_path) as zf:
        df = pd.read_csv(zf.open("corpus.lcma_labels.tsv"), sep="\t", keep_default_na=False, dtype=str)
    assert set(df.corpus) == {"other"}


def test_duplicate_piece_names(corpus_dir, capsys):
    write_tilia_json(corpus_dir / "c" / "piece1.json", {"Form": GOOD_COMPONENTS})
    assert run(["extract", "-d", str(corpus_dir)]) == 2
    err = capsys.readouterr().err
    assert str(corpus_dir / "a" / "piece1.json") in err
    assert str(corpus_dir / "c" / "piece1.json") in err
    assert not list(corpus_dir.rglob("*.lcma_labels.*"))


def test_duplicate_names_of_skipped_files_are_ignored(corpus_dir):
    (corpus_dir / "c").mkdir()
    (corpus_dir / "c" / "piece1.json").write_text(json.dumps({"other": 1}), encoding="utf-8")
    assert run(["extract", "-d", str(corpus_dir)]) == 0


# ---------------------------------------------------------------------------
# -z
# ---------------------------------------------------------------------------


def test_add_to_existing_package(corpus_dir, tmp_path):
    zip_path, descriptor_path = fake_package(tmp_path / "release")
    before = json.loads(descriptor_path.read_text(encoding="utf-8"))
    with zipfile.ZipFile(zip_path) as zf:
        member_before = zf.read("corpus.fake.tsv")
        info_before = zf.getinfo("corpus.fake.tsv")
    assert run(["extract", "-d", str(corpus_dir), "-z", str(zip_path)]) == 0
    with zipfile.ZipFile(zip_path) as zf:
        assert zf.namelist() == ["corpus.fake.tsv", "corpus.lcma_labels.tsv"]
        assert zf.read("corpus.fake.tsv") == member_before
        info_after = zf.getinfo("corpus.fake.tsv")
        assert (info_after.CRC, info_after.compress_type, info_after.header_offset, info_after.compress_size) == (
            info_before.CRC,
            info_before.compress_type,
            info_before.header_offset,
            info_before.compress_size,
        )
        assert zf.getinfo("corpus.lcma_labels.tsv").compress_type == zipfile.ZIP_DEFLATED
        df = pd.read_csv(zf.open("corpus.lcma_labels.tsv"), sep="\t", keep_default_na=False, dtype=str)
    assert len(df) == 8
    after = json.loads(descriptor_path.read_text(encoding="utf-8"))
    assert list(after) == list(before)
    assert after["resources"][0] == before["resources"][0]
    assert after["creator"] == before["creator"]
    resource = after["resources"][1]
    assert resource["name"] == "corpus.lcma_labels"
    assert (resource["path"], resource["compression"], resource["innerpath"]) == (
        "corpus.zip",
        "zip",
        "corpus.lcma_labels.tsv",
    )
    assert resource["creator"]["name"] == "musicalform"
    assert frictionless.validate(str(descriptor_path)).valid
    assert sorted(p.name for p in zip_path.parent.iterdir()) == ["corpus.datapackage.json", "corpus.zip"]


def test_create_new_package(corpus_dir, tmp_path):
    zip_path = tmp_path / "new" / "fresh.zip"
    assert run(["extract", "-d", str(corpus_dir), "-z", str(zip_path)]) == 0
    descriptor_path = tmp_path / "new" / "fresh.datapackage.json"
    descriptor = json.loads(descriptor_path.read_text(encoding="utf-8"))
    assert descriptor["name"] == "fresh"
    assert [r["name"] for r in descriptor["resources"]] == ["fresh.lcma_labels"]
    with zipfile.ZipFile(zip_path) as zf:
        assert zf.namelist() == ["fresh.lcma_labels.tsv"]
    assert frictionless.validate(str(descriptor_path)).valid


def test_package_label_errors(tmp_path):
    path = write_tilia_json(
        tmp_path / "in" / "piece1.json", {"Form": GOOD_COMPONENTS + [make_component("cad - cnt", 4, 6)]}
    )
    zip_path, descriptor_path = fake_package(tmp_path / "release")
    assert run(["extract", "-j", str(path), "-z", str(zip_path)]) == 1
    assert (zip_path.parent / "corpus.lcma_labels.errors").is_file()
    assert not (zip_path.parent / "corpus.datapackage.errors").exists()


def test_package_schema_errors(tmp_path):
    path = write_tilia_json(tmp_path / "in" / "piece1.json", {"Form": GOOD_COMPONENTS})
    zip_path, descriptor_path = fake_package(tmp_path / "release")
    descriptor = json.loads(descriptor_path.read_text(encoding="utf-8"))
    descriptor["resources"][0]["schema"]["fields"][2]["type"] = "date"  # invalidates the fake resource
    descriptor_path.write_text(json.dumps(descriptor), encoding="utf-8")
    assert run(["extract", "-j", str(path), "-z", str(zip_path)]) == 1
    errors = (zip_path.parent / "corpus.datapackage.errors").read_text(encoding="utf-8")
    assert errors.startswith("To reproduce: frictionless validate corpus.datapackage.json")
    assert "'name': 'corpus.fake'" in errors
    assert "'name': 'corpus.lcma_labels'" not in errors


def _snapshot(folder):
    return {p.name: p.read_bytes() for p in folder.iterdir()}


def test_missing_package_descriptor(corpus_dir, tmp_path, capsys):
    zip_path, descriptor_path = fake_package(tmp_path / "release")
    descriptor_path.unlink()
    before = _snapshot(zip_path.parent)
    assert run(["extract", "-d", str(corpus_dir), "-z", str(zip_path)]) == 2
    assert "undescribed" in capsys.readouterr().err
    assert _snapshot(zip_path.parent) == before


def test_existing_member(corpus_dir, tmp_path, capsys):
    zip_path, descriptor_path = fake_package(tmp_path / "release")
    with zipfile.ZipFile(zip_path, "a") as zf:
        zf.writestr("corpus.lcma_labels.tsv", "x\n")
    before = _snapshot(zip_path.parent)
    assert run(["extract", "-d", str(corpus_dir), "-z", str(zip_path)]) == 2
    assert "already contains the member corpus.lcma_labels.tsv" in capsys.readouterr().err
    assert _snapshot(zip_path.parent) == before


def test_existing_resource(corpus_dir, tmp_path, capsys):
    zip_path, descriptor_path = fake_package(tmp_path / "release")
    descriptor = json.loads(descriptor_path.read_text(encoding="utf-8"))
    descriptor["resources"].append({"name": "corpus.lcma_labels"})
    descriptor_path.write_text(json.dumps(descriptor), encoding="utf-8")
    before = _snapshot(zip_path.parent)
    assert run(["extract", "-d", str(corpus_dir), "-z", str(zip_path)]) == 2
    assert "already contains a resource named corpus.lcma_labels" in capsys.readouterr().err
    assert _snapshot(zip_path.parent) == before


def test_rerun_on_package_stops(corpus_dir, tmp_path):
    zip_path, descriptor_path = fake_package(tmp_path / "release")
    assert run(["extract", "-d", str(corpus_dir), "-z", str(zip_path)]) == 0
    before = _snapshot(zip_path.parent)
    assert run(["extract", "-d", str(corpus_dir), "-z", str(zip_path)]) == 2
    assert _snapshot(zip_path.parent) == before


def test_descriptor_write_failure_exit_status_3(corpus_dir, tmp_path, monkeypatch, capsys):
    zip_path, descriptor_path = fake_package(tmp_path / "release")

    def fail(*args, **kwargs):
        raise OSError("disk full")

    descriptor_before = descriptor_path.read_bytes()
    monkeypatch.setattr(musicalform.datapackage, "write_descriptor", fail)
    assert run(["extract", "-d", str(corpus_dir), "-z", str(zip_path)]) == 3
    assert descriptor_path.read_bytes() == descriptor_before
    err = capsys.readouterr().err
    assert "corpus.lcma_labels.tsv" in err and "disk full" in err
    with zipfile.ZipFile(zip_path) as zf:
        assert "corpus.lcma_labels.tsv" in zf.namelist()


# ---------------------------------------------------------------------------
# Table format: -o .csv, -o DIR/.csv, -z ZIP -o .csv
# ---------------------------------------------------------------------------


def assert_csv_resource(resource):
    assert (resource["format"], resource["mediatype"]) == ("csv", "text/csv")
    assert resource["dialect"] == {"csv": {"delimiter": ","}}


def test_bare_csv_suffix_with_json(tmp_path, monkeypatch):
    path = write_tilia_json(tmp_path / "folder" / "piece1.json", {"Form": GOOD_COMPONENTS})
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    assert run(["extract", "-j", str(path), "-o", ".csv"]) == 0
    assert list(cwd.iterdir()) == []
    assert sorted(p.name for p in path.parent.iterdir()) == sorted(
        ["piece1.json", "piece1.lcma_labels.csv", "piece1.lcma_labels.resource.json"]
    )
    assert len(read_table(path.parent / "piece1.lcma_labels.csv", sep=",")) == 4
    descriptor = path.parent / "piece1.lcma_labels.resource.json"
    resource = json.loads(descriptor.read_text(encoding="utf-8"))
    assert resource["path"] == "piece1.lcma_labels.csv"
    assert_csv_resource(resource)
    assert frictionless.validate(str(descriptor)).valid


def test_bare_csv_suffix_with_directory(corpus_dir):
    assert run(["extract", "-d", str(corpus_dir), "-o", ".CSV"]) == 0
    for sub, stem in (("a", "piece1"), ("b", "piece2")):
        assert (corpus_dir / sub / f"{stem}.lcma_labels.csv").is_file()
        assert not (corpus_dir / sub / f"{stem}.lcma_labels.tsv").exists()
        descriptor = corpus_dir / sub / f"{stem}.lcma_labels.resource.json"
        assert_csv_resource(json.loads(descriptor.read_text(encoding="utf-8")))
        assert frictionless.validate(str(descriptor)).valid


@pytest.mark.parametrize("suffix, sep", [(".csv", ","), (".tsv", "\t")])
def test_directory_with_suffix(corpus_dir, tmp_path, suffix, sep):
    out = tmp_path / "out"
    assert run(["extract", "-d", str(corpus_dir), "-o", str(out / suffix)]) == 0
    assert sorted(p.name for p in out.iterdir()) == sorted(
        [
            "piece1.lcma_labels.resource.json",
            f"piece1.lcma_labels{suffix}",
            "piece2.lcma_labels.resource.json",
            f"piece2.lcma_labels{suffix}",
        ]
    )
    assert len(read_table(out / f"piece2.lcma_labels{suffix}", sep=sep)) == 4
    for stem in ("piece1", "piece2"):
        descriptor = out / f"{stem}.lcma_labels.resource.json"
        resource = json.loads(descriptor.read_text(encoding="utf-8"))
        assert resource["format"] == suffix[1:]
        assert frictionless.validate(str(descriptor)).valid


def test_current_directory_with_suffix(tmp_path, monkeypatch):
    path = write_tilia_json(tmp_path / "in" / "piece1.json", {"Form": GOOD_COMPONENTS})
    cwd = tmp_path / "cwd"
    cwd.mkdir()
    monkeypatch.chdir(cwd)
    assert run(["extract", "-j", str(path), "-o", "./.csv"]) == 0
    assert sorted(p.name for p in cwd.iterdir()) == ["piece1.lcma_labels.csv", "piece1.lcma_labels.resource.json"]


def test_per_file_rerun_in_other_format_keeps_old_table(tmp_path):
    path = write_tilia_json(tmp_path / "piece1.json", {"Form": GOOD_COMPONENTS})
    assert run(["extract", "-j", str(path)]) == 0
    tsv_before = (tmp_path / "piece1.lcma_labels.tsv").read_bytes()
    assert run(["extract", "-j", str(path), "-o", ".csv"]) == 0
    assert (tmp_path / "piece1.lcma_labels.tsv").read_bytes() == tsv_before
    resource = json.loads((tmp_path / "piece1.lcma_labels.resource.json").read_text(encoding="utf-8"))
    assert resource["path"] == "piece1.lcma_labels.csv"


def test_csv_quoting_round_trip(tmp_path):
    comment = 'first, second\nthird "quoted"'
    path = write_tilia_json(tmp_path / "piece1.json", {"Form": [make_component("bi", 0.0, 2.0, comments=comment)]})
    assert run(["extract", "-j", str(path), "-o", ".csv"]) == 0
    rows = frictionless.Resource(str(tmp_path / "piece1.lcma_labels.resource.json")).read_rows()
    assert [row["comments"] for row in rows] == [comment]


def test_create_new_csv_package(corpus_dir, tmp_path):
    zip_path = tmp_path / "new" / "fresh.zip"
    assert run(["extract", "-d", str(corpus_dir), "-z", str(zip_path), "-o", ".csv"]) == 0
    descriptor_path = tmp_path / "new" / "fresh.datapackage.json"
    resource = json.loads(descriptor_path.read_text(encoding="utf-8"))["resources"][0]
    assert resource["name"] == "fresh.lcma_labels"
    assert resource["innerpath"] == "fresh.lcma_labels.csv"
    assert_csv_resource(resource)
    with zipfile.ZipFile(zip_path) as zf:
        assert zf.namelist() == ["fresh.lcma_labels.csv"]
        df = pd.read_csv(zf.open("fresh.lcma_labels.csv"), keep_default_na=False, dtype=str)
    assert len(df) == 8
    assert frictionless.validate(str(descriptor_path)).valid


def test_add_csv_to_existing_package(corpus_dir, tmp_path):
    zip_path, descriptor_path = fake_package(tmp_path / "release")
    before = json.loads(descriptor_path.read_text(encoding="utf-8"))
    with zipfile.ZipFile(zip_path) as zf:
        member_before = zf.read("corpus.fake.tsv")
        info_before = zf.getinfo("corpus.fake.tsv")
    assert run(["extract", "-d", str(corpus_dir), "-z", str(zip_path), "-o", ".csv"]) == 0
    with zipfile.ZipFile(zip_path) as zf:
        assert zf.namelist() == ["corpus.fake.tsv", "corpus.lcma_labels.csv"]
        assert zf.read("corpus.fake.tsv") == member_before
        info_after = zf.getinfo("corpus.fake.tsv")
        assert (info_after.CRC, info_after.compress_type, info_after.header_offset, info_after.compress_size) == (
            info_before.CRC,
            info_before.compress_type,
            info_before.header_offset,
            info_before.compress_size,
        )
        assert zf.getinfo("corpus.lcma_labels.csv").compress_type == zipfile.ZIP_DEFLATED
    after = json.loads(descriptor_path.read_text(encoding="utf-8"))
    assert list(after) == list(before)
    assert after["resources"][0] == before["resources"][0]
    resource = after["resources"][1]
    assert (resource["path"], resource["compression"], resource["innerpath"]) == (
        "corpus.zip",
        "zip",
        "corpus.lcma_labels.csv",
    )
    assert_csv_resource(resource)
    assert frictionless.validate(str(descriptor_path)).valid


def test_csv_quoting_round_trip_in_package(tmp_path):
    comment = 'first, second\nthird "quoted"'
    path = write_tilia_json(
        tmp_path / "in" / "piece1.json", {"Form": [make_component("bi", 0.0, 2.0, comments=comment)]}
    )
    zip_path, descriptor_path = fake_package(tmp_path / "release")
    assert run(["extract", "-j", str(path), "-z", str(zip_path), "-o", ".csv"]) == 0
    resource = frictionless.Package(str(descriptor_path)).get_resource("corpus.lcma_labels")
    assert [row["comments"] for row in resource.read_rows()] == [comment]


@pytest.mark.parametrize(
    "first, second, found",
    [
        ([], ["-o", ".csv"], "corpus.lcma_labels.tsv"),
        (["-o", ".csv"], [], "corpus.lcma_labels.csv"),
        (["-o", ".csv"], ["-o", ".csv"], "corpus.lcma_labels.csv"),
        (["-o", ".csv"], ["-o", ".tsv"], "corpus.lcma_labels.csv"),
    ],
)
def test_package_rerun_in_either_format_stops(corpus_dir, tmp_path, capsys, first, second, found):
    zip_path, _ = fake_package(tmp_path / "release")
    assert run(["extract", "-d", str(corpus_dir), "-z", str(zip_path)] + first) == 0
    capsys.readouterr()
    before = _snapshot(zip_path.parent)
    assert run(["extract", "-d", str(corpus_dir), "-z", str(zip_path)] + second) == 2
    assert f"already contains the member {found}" in capsys.readouterr().err
    assert _snapshot(zip_path.parent) == before


@pytest.mark.parametrize("output", ["all.csv", "all.tsv", "out", "out/.csv", "./.csv"])
def test_zip_with_output_other_than_suffix(corpus_dir, tmp_path, monkeypatch, capsys, output):
    monkeypatch.chdir(tmp_path)
    zip_path = tmp_path / "pkg.zip"
    corpus_before = sorted(corpus_dir.rglob("*"))
    assert run(["extract", "-d", str(corpus_dir), "-z", str(zip_path), "-o", output]) == 2
    assert "with -z, -o takes only a suffix (.tsv or .csv)" in capsys.readouterr().err
    assert sorted(p.name for p in tmp_path.iterdir()) == ["my_corpus"]
    assert sorted(corpus_dir.rglob("*")) == corpus_before


# ---------------------------------------------------------------------------
# Unusable input and exit status 2
# ---------------------------------------------------------------------------


def test_json_not_tilia(tmp_path, capsys):
    path = tmp_path / "other.json"
    path.write_text(json.dumps({"name": "x", "timelines": []}), encoding="utf-8")
    assert run(["extract", "-j", str(path)]) == 2
    assert "not a TiLiA export" in capsys.readouterr().err
    assert sorted(p.name for p in tmp_path.iterdir()) == ["other.json"]


def test_json_without_hierarchy_timeline(tmp_path):
    path = tmp_path / "beats.json"
    path.write_text(json.dumps({"timelines": [{"kind": "Beat", "components": [{"time": 0}]}]}), encoding="utf-8")
    assert run(["extract", "-j", str(path)]) == 2


def test_directory_without_qualifying_files(tmp_path, capsys):
    folder = tmp_path / "empty"
    folder.mkdir()
    (folder / "other.json").write_text(json.dumps({"x": 1}), encoding="utf-8")
    assert run(["extract", "-d", str(folder)]) == 2
    assert "No TiLiA export" in capsys.readouterr().err
    assert sorted(p.name for p in folder.iterdir()) == ["other.json"]


def test_missing_input(tmp_path):
    assert run(["extract", "-j", str(tmp_path / "missing.json")]) == 2
    assert run(["extract", "-d", str(tmp_path / "missing")]) == 2


def test_usage_error_exit_status_2(tmp_path):
    with pytest.raises(SystemExit) as excinfo:
        run(["extract", "-j", "a.json", "-d", "dir"])
    assert excinfo.value.code == 2


def test_missing_frictionless(tmp_path, monkeypatch, capsys):
    path = write_tilia_json(tmp_path / "piece1.json", {"Form": GOOD_COMPONENTS})
    monkeypatch.setitem(sys.modules, "frictionless", None)
    assert run(["extract", "-j", str(path)]) == 2
    assert 'pip install "musicalform[datapackage]"' in capsys.readouterr().err
    assert sorted(p.name for p in tmp_path.iterdir()) == ["piece1.json"]


MALFORMED_TILIA = [
    {"timelines": {"a": {"kind": "Hierarchy"}}},
    {"timelines": [1, 2]},
    {"timelines": [{"kind": "Hierarchy", "name": "Form", "components": {"a": make_component("bi", 0.0, 1.0)}}]},
]


@pytest.mark.parametrize("content", MALFORMED_TILIA)
def test_malformed_tilia_json_with_json_option(content, tmp_path, capsys):
    path = tmp_path / "malformed.json"
    path.write_text(json.dumps(content), encoding="utf-8")
    assert run(["extract", "-j", str(path)]) == 2
    assert "is not a TiLiA export" in capsys.readouterr().err
    assert sorted(p.name for p in tmp_path.iterdir()) == ["malformed.json"]


@pytest.mark.parametrize("content", MALFORMED_TILIA)
def test_malformed_tilia_json_skipped_with_directory_option(content, corpus_dir, tmp_path, capsys):
    (corpus_dir / "malformed.json").write_text(json.dumps(content), encoding="utf-8")
    table = tmp_path / "all.tsv"
    assert run(["extract", "-d", str(corpus_dir), "-o", str(table), "-v"]) == 0
    assert "Skipping" in capsys.readouterr().out
    assert list(read_table(table).piece.unique()) == ["piece1", "piece2"]


def test_stale_package_errors_files_removed(corpus_dir, tmp_path):
    zip_path, _ = fake_package(tmp_path / "release")
    stale = [zip_path.parent / "corpus.datapackage.errors", zip_path.parent / "corpus.lcma_labels.errors"]
    for path in stale:
        path.write_text("stale", encoding="utf-8")
    assert run(["extract", "-d", str(corpus_dir), "-z", str(zip_path)]) == 0
    assert not any(path.exists() for path in stale)
    assert sorted(p.name for p in zip_path.parent.iterdir()) == ["corpus.datapackage.json", "corpus.zip"]


def test_non_ascii_stem_errors_file_and_resource_name(tmp_path):
    path = write_tilia_json(
        tmp_path / "D790ländler07.json", {"Form": GOOD_COMPONENTS + [make_component("cad - cnt", 4.0, 6.0)]}
    )
    assert run(["extract", "-j", str(path)]) == 1
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "D790ländler07.json",
        "D790ländler07.lcma_labels.errors",
        "D790ländler07.lcma_labels.resource.json",
        "D790ländler07.lcma_labels.tsv",
    ]
    resource = json.loads((tmp_path / "D790ländler07.lcma_labels.resource.json").read_text(encoding="utf-8"))
    assert resource["name"] == "d790l_ndler07.lcma_labels"
    assert frictionless.validate(str(tmp_path / "D790ländler07.lcma_labels.resource.json")).valid
