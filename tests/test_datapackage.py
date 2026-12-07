import json
import zipfile

import frictionless
import pandas as pd
import pytest

from musicalform import __version__
from musicalform.datapackage import (
    PreconditionError,
    add_table_to_package,
    errors_file_path,
    load_schema,
    make_resource_descriptor,
    musicalform_creator,
    package_descriptor_path,
    prepare_package_target,
    valid_name,
)
from musicalform.table import COLUMNS, FACET, form_label_table

from .conftest import make_component, write_tilia_json


def test_schema_is_valid_table_schema():
    schema = load_schema(FACET)
    assert schema["facet"] == FACET
    report = frictionless.Schema.validate_descriptor(schema)
    assert report.valid, report.flatten(["message"])


def test_table_columns_equal_schema_fields(tmp_path):
    field_names = [field["name"] for field in load_schema(FACET)["fields"]]
    assert list(COLUMNS) == field_names
    path = write_tilia_json(tmp_path / "p.json", {"Form": [make_component("bi", 0.0, 1.0)]})
    df, _ = form_label_table(path, corpus="c")
    assert list(df.columns) == field_names


def test_schema_fields_have_descriptions():
    assert all(field["description"].strip() for field in load_schema(FACET)["fields"])


def test_schema_primary_key_is_the_level_address_or_the_time():
    schema = load_schema(FACET)
    assert schema["primaryKey"] == ["corpus", "piece", "timeline", "level", "nth_on_level", "interpretation", "time"]
    required = {field["name"] for field in schema["fields"] if field.get("constraints", {}).get("required")}
    assert required == {"corpus", "piece", "kind", "timeline"}


@pytest.mark.parametrize(
    "name, expected",
    [
        ("annotation_pilot.lcma_labels", "annotation_pilot.lcma_labels"),
        ("D790ländler07.lcma_labels", "d790l_ndler07.lcma_labels"),
        ("BWV 1007.lcma_labels", "bwv_1007.lcma_labels"),
    ],
)
def test_valid_name(name, expected):
    assert valid_name(name) == expected


def test_resource_descriptor_keys():
    descriptor = make_resource_descriptor("x.lcma_labels", "x.tsv", {"fields": []}, creator=musicalform_creator())
    assert list(descriptor) == [
        "name",
        "type",
        "path",
        "scheme",
        "format",
        "mediatype",
        "encoding",
        "dialect",
        "schema",
        "creator",
    ]
    assert descriptor["dialect"] == {"csv": {"delimiter": "\t"}}
    assert descriptor["creator"]["softwareVersion"] == __version__
    assert "commit" not in descriptor["creator"]
    zipped = make_resource_descriptor("x.lcma_labels", "x.zip", {"fields": []}, innerpath="x.lcma_labels.tsv")
    assert (zipped["compression"], zipped["innerpath"]) == ("zip", "x.lcma_labels.tsv")
    assert list(zipped)[6:8] == ["compression", "innerpath"]


def test_csv_resource_descriptor():
    descriptor = make_resource_descriptor("x.lcma_labels", "x.csv", {"fields": []}, fmt="csv")
    assert (descriptor["format"], descriptor["mediatype"]) == ("csv", "text/csv")
    assert descriptor["dialect"] == {"csv": {"delimiter": ","}}


def test_errors_file_path(tmp_path):
    assert errors_file_path(tmp_path / "all.resource.json") == tmp_path / "all.resource.errors"
    assert errors_file_path(tmp_path / "c.datapackage.json") == tmp_path / "c.datapackage.errors"
    assert package_descriptor_path(tmp_path / "c.zip") == tmp_path / "c.datapackage.json"


def _package(tmp_path, name="corpus", members=("corpus.fake.tsv",), resources=("corpus.fake",)):
    zip_path = tmp_path / f"{name}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for member in members:
            zf.writestr(member, pd.DataFrame({"a": [1]}).to_csv(sep="\t", index=False))
    descriptor = {"name": name, "resources": [{"name": r} for r in resources]}
    (tmp_path / f"{name}.datapackage.json").write_text(json.dumps(descriptor), encoding="utf-8")
    return zip_path


def test_prepare_package_target_existing(tmp_path):
    target = prepare_package_target(_package(tmp_path), FACET)
    assert target.package_name == "corpus"
    assert target.member == "corpus.lcma_labels.tsv"
    assert target.resource_name == "corpus.lcma_labels"
    assert not target.is_new


def test_prepare_package_target_csv(tmp_path):
    target = prepare_package_target(_package(tmp_path), FACET, fmt="csv")
    assert target.fmt == "csv"
    assert target.member == "corpus.lcma_labels.csv"
    assert prepare_package_target(tmp_path / "new.zip", FACET, fmt="csv").member == "new.lcma_labels.csv"


def test_add_table_to_package_in_csv(tmp_path):
    zip_path = _package(tmp_path)
    target = prepare_package_target(zip_path, FACET, fmt="csv")
    df = pd.DataFrame({"a": ["x, y"]})
    resource = add_table_to_package(target, df, {"fields": [{"name": "a", "type": "string"}]})
    assert (resource["format"], resource["innerpath"]) == ("csv", "corpus.lcma_labels.csv")
    with zipfile.ZipFile(zip_path) as zf:
        assert zf.read("corpus.lcma_labels.csv") == b'a\n"x, y"\n'


def test_prepare_package_target_new(tmp_path):
    target = prepare_package_target(tmp_path / "New Corpus.zip", FACET)
    assert target.is_new
    assert target.package_name == "new_corpus"


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"members": ("corpus.lcma_labels.tsv",)}, "already contains the member corpus.lcma_labels.tsv"),
        ({"members": ("corpus.lcma_labels.csv",)}, "already contains the member corpus.lcma_labels.csv"),
        ({"resources": ("corpus.lcma_labels",)}, "already contains a resource"),
    ],
)
@pytest.mark.parametrize("fmt", ["tsv", "csv"])
def test_prepare_package_target_existing_member_or_resource(tmp_path, kwargs, message, fmt):
    zip_path = _package(tmp_path, **kwargs)
    with pytest.raises(PreconditionError, match=message):
        prepare_package_target(zip_path, FACET, fmt=fmt)


def test_prepare_package_target_missing_descriptor(tmp_path):
    zip_path = _package(tmp_path)
    package_descriptor_path(zip_path).unlink()
    with pytest.raises(PreconditionError, match="undescribed"):
        prepare_package_target(zip_path, FACET)


def test_prepare_package_target_descriptor_without_zip(tmp_path):
    (tmp_path / "corpus.datapackage.json").write_text('{"name": "corpus", "resources": []}', encoding="utf-8")
    with pytest.raises(PreconditionError, match="does not exist"):
        prepare_package_target(tmp_path / "corpus.zip", FACET)
