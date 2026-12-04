"""Frictionless descriptors for tables written by musicalform, and adding tables to datapackage ZIPs.

The descriptors follow the conventions of ms3: standalone resource descriptors named
``<name>.resource.json``, and packages consisting of ``<name>.zip`` and ``<name>.datapackage.json``
side by side. Tables are tab-separated by default, as in ms3, and can be written comma-separated.
The functions take the table's facet name, DataFrame and schema as arguments, so the module can
serve any table.

frictionless and PyYAML are optional dependencies (``pip install "musicalform[datapackage]"``) and
are imported only by the functions that use them.
"""

from __future__ import annotations

import json
import re
import zipfile
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from pprint import pformat
from typing import Literal, Optional

import pandas as pd

from musicalform import __version__

INSTALL_HINT = 'pip install "musicalform[datapackage]"'

FRICTIONLESS_NAME_REGEX = r"^([-a-z0-9._/])+$"
FRICTIONLESS_NAME_INVERSE = r"[^-a-z0-9._/]"

TableFormat = Literal["tsv", "csv"]

TABLE_FORMATS: dict[str, dict] = {
    "tsv": {"format": "tsv", "mediatype": "text/tsv", "delimiter": "\t"},
    "csv": {"format": "csv", "mediatype": "text/csv", "delimiter": ","},
}


class MissingDependencyError(ImportError):
    """frictionless or PyYAML is not installed."""


class PreconditionError(Exception):
    """A table cannot be added to a datapackage ZIP. Nothing has been written."""


class DescriptorWriteError(Exception):
    """The table was appended to the ZIP, but the package descriptor could not be written."""

    def __init__(self, member: str, zip_path: Path, descriptor_path: Path, cause: BaseException):
        super().__init__(member, zip_path, descriptor_path, cause)
        self.member = member
        self.zip_path = zip_path
        self.descriptor_path = descriptor_path
        self.cause = cause

    def __str__(self) -> str:
        return (
            f"The member {self.member} was appended to {self.zip_path}, but writing the package descriptor "
            f"{self.descriptor_path} failed: {self.cause!r}. "
            f"The member {self.member} is now not described by any resource."
        )


# ---------------------------------------------------------------------------
# Dependencies, schemas, names
# ---------------------------------------------------------------------------


def require_dependencies() -> None:
    """Raise :class:`MissingDependencyError` if frictionless or PyYAML cannot be imported."""
    try:
        import frictionless  # noqa: F401
        import yaml  # noqa: F401
    except ImportError as e:
        raise MissingDependencyError(
            f"This command needs the optional dependencies frictionless and PyYAML ({e}). "
            f"Install them with: {INSTALL_HINT}"
        ) from e


def load_schema(facet: str) -> dict:
    """Load the Table Schema ``schemas/<facet>.schema.yaml`` from the package data."""
    import yaml

    text = (files("musicalform") / "schemas" / f"{facet}.schema.yaml").read_text(encoding="utf-8")
    return yaml.safe_load(text)


def valid_name(name: str, replace_char: str = "_") -> str:
    """Turn ``name`` into a valid Frictionless resource or package name, as ms3 does.

    Frictionless names consist of lowercase ASCII letters, digits, and ``-._/``. The name is
    lowercased, and every other character is replaced by ``replace_char``.
    """
    name = name.lower()
    if not re.match(FRICTIONLESS_NAME_REGEX, name):
        name = re.sub(FRICTIONLESS_NAME_INVERSE, replace_char, name)
    return name


def musicalform_creator() -> dict:
    """The ``creator`` entry that identifies musicalform as the software that wrote a resource."""
    return {
        "@context": "https://schema.org/",
        "@type": "SoftwareApplication",
        "@id": "https://pypi.org/project/musicalform/",
        "name": "musicalform",
        "description": "A Python library for representing and validating musical form annotation labels.",
        "softwareVersion": __version__,
    }


def table_format(table_path: str | Path) -> TableFormat:
    """``csv`` for a path ending in ``.csv``, otherwise ``tsv``."""
    return "csv" if Path(table_path).suffix.lower() == ".csv" else "tsv"


# ---------------------------------------------------------------------------
# Descriptors and tables
# ---------------------------------------------------------------------------


def make_resource_descriptor(
    name: str,
    path: str,
    schema: dict,
    fmt: TableFormat = "tsv",
    innerpath: Optional[str] = None,
    creator: Optional[dict] = None,
) -> dict:
    """Assemble a resource descriptor with the keys and key order that ms3 uses.

    Args:
        name: Resource name. It is passed through :func:`valid_name`.
        path: Path of the table (or of the ZIP containing it), relative to the descriptor.
        schema: The Table Schema, embedded inline.
        fmt: ``tsv`` or ``csv``.
        innerpath: The table's member name if ``path`` is a ZIP file.
        creator: Optional ``creator`` entry added after the schema.
    """
    table = TABLE_FORMATS[fmt]
    descriptor = {
        "name": valid_name(name),
        "type": "table",
        "path": path,
        "scheme": "file",
        "format": table["format"],
        "mediatype": table["mediatype"],
    }
    if innerpath is not None:
        descriptor["compression"] = "zip"
        descriptor["innerpath"] = innerpath
    descriptor["encoding"] = "utf-8"
    descriptor["dialect"] = {"csv": {"delimiter": table["delimiter"]}}
    descriptor["schema"] = schema
    if creator is not None:
        descriptor["creator"] = creator
    return descriptor


def table_to_text(df: pd.DataFrame, fmt: TableFormat = "tsv") -> str:
    """Serialize a table without its index, with ``\\n`` line endings."""
    return df.to_csv(sep=TABLE_FORMATS[fmt]["delimiter"], index=False, lineterminator="\n")


def write_table(df: pd.DataFrame, table_path: str | Path, fmt: TableFormat = "tsv") -> None:
    table_path = Path(table_path)
    table_path.parent.mkdir(parents=True, exist_ok=True)
    with open(table_path, "w", encoding="utf-8", newline="") as f:
        f.write(table_to_text(df, fmt))


def write_descriptor(descriptor: dict, descriptor_path: str | Path) -> None:
    """Write a descriptor as JSON with an indentation of 2, as ms3 does."""
    descriptor_path = Path(descriptor_path)
    descriptor_path.parent.mkdir(parents=True, exist_ok=True)
    with open(descriptor_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(descriptor, f, indent=2)


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def errors_file_path(descriptor_path: str | Path) -> Path:
    """The schema errors file: the descriptor's path with ``.json`` replaced by ``.errors``."""
    return Path(descriptor_path).with_suffix(".errors")


def write_messages_or_remove(messages_file: str | Path, messages: list[str], header: str) -> bool:
    """Write ``messages`` below ``header`` in ms3's format, or remove the file if there are none.

    Returns:
        True if the file was written.
    """
    messages_file = Path(messages_file)
    if not messages:
        if messages_file.is_file():
            messages_file.unlink()
        return False
    messages_file.parent.mkdir(parents=True, exist_ok=True)
    with open(messages_file, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"{header}\n{'=' * len(header)}\n\n")
        f.write("\n".join(messages))
    return True


def validate_descriptor(descriptor_path: str | Path) -> bool:
    """Validate a resource or package descriptor with frictionless and write or remove its errors file.

    The errors file (see :func:`errors_file_path`) follows ms3's format: a header with the command
    that reproduces the validation, then one block per failing task (``pprint.pformat(task)``).
    Errors that frictionless reports outside of any task, such as an invalid descriptor, are
    written as one block each before the task blocks.

    Returns:
        True if the descriptor is valid, in which case an existing errors file has been removed.
    """
    import frictionless

    descriptor_path = Path(descriptor_path)
    report = frictionless.validate(str(descriptor_path))
    blocks = [pformat(error) for error in report.errors]
    blocks += [pformat(task) for task in report.tasks if not task.valid]
    header = f"To reproduce: frictionless validate {descriptor_path.name}"
    write_messages_or_remove(errors_file_path(descriptor_path), blocks, header)
    return report.valid


# ---------------------------------------------------------------------------
# Datapackage ZIPs
# ---------------------------------------------------------------------------


def package_descriptor_path(zip_path: str | Path) -> Path:
    """``<ZIP stem>.datapackage.json`` in the folder of the ZIP."""
    zip_path = Path(zip_path)
    return zip_path.with_name(f"{zip_path.stem}.datapackage.json")


@dataclass
class PackageTarget:
    """A datapackage ZIP that a table is to be added to, after its preconditions have been checked."""

    zip_path: Path
    descriptor_path: Path
    package_name: str
    facet: str
    descriptor: Optional[dict] = None
    """The existing package descriptor, or None if ZIP and descriptor are to be created."""
    fmt: TableFormat = "tsv"
    """The format of the member: ``tsv`` or ``csv``."""

    @property
    def resource_name(self) -> str:
        return f"{self.package_name}.{self.facet}"

    @property
    def member(self) -> str:
        return f"{self.resource_name}.{self.fmt}"

    @property
    def is_new(self) -> bool:
        return self.descriptor is None


def prepare_package_target(zip_path: str | Path, facet: str, fmt: TableFormat = "tsv") -> PackageTarget:
    """Check the preconditions for adding the table ``facet`` in the format ``fmt`` to a datapackage ZIP.

    If the ZIP does not exist, ZIP and package descriptor will be created and the package is named
    after the ZIP's stem. Otherwise the package descriptor ``<ZIP stem>.datapackage.json`` must
    exist, the ZIP must not contain the member ``<package name>.<facet>.tsv`` or
    ``<package name>.<facet>.csv``, and the descriptor must not contain a resource named
    ``<package name>.<facet>``. A package can therefore hold the table in one format only.

    Raises:
        PreconditionError: If a precondition fails. Nothing has been written.
    """
    zip_path = Path(zip_path)
    descriptor_path = package_descriptor_path(zip_path)
    if not zip_path.exists():
        if descriptor_path.exists():
            raise PreconditionError(
                f"{zip_path} does not exist, but its package descriptor {descriptor_path} does. "
                f"Creating a new package would overwrite the descriptor."
            )
        return PackageTarget(zip_path, descriptor_path, valid_name(zip_path.stem), facet, fmt=fmt)
    if not zipfile.is_zipfile(zip_path):
        raise PreconditionError(f"{zip_path} is not a ZIP file.")
    if not descriptor_path.is_file():
        raise PreconditionError(
            f"{zip_path} exists, but its package descriptor {descriptor_path} does not. "
            f"Adding a table would leave the other members of the ZIP undescribed."
        )
    try:
        with open(descriptor_path, "r", encoding="utf-8") as f:
            descriptor = json.load(f)
    except (OSError, ValueError) as e:
        raise PreconditionError(f"Cannot read the package descriptor {descriptor_path}: {e}") from e
    if not isinstance(descriptor, dict) or not isinstance(descriptor.get("resources", []), list):
        raise PreconditionError(f"{descriptor_path} is not a package descriptor with a list of resources.")
    package_name = descriptor.get("name") or valid_name(zip_path.stem)
    target = PackageTarget(zip_path, descriptor_path, package_name, facet, descriptor, fmt=fmt)
    with zipfile.ZipFile(zip_path) as zf:
        members = zf.namelist()
    for member in (f"{target.resource_name}.{other}" for other in TABLE_FORMATS):
        if member in members:
            raise PreconditionError(
                f"{zip_path} already contains the member {member}. Replacing a member is not supported."
            )
    if any(resource.get("name") == target.resource_name for resource in descriptor.get("resources", [])):
        raise PreconditionError(
            f"{descriptor_path} already contains a resource named {target.resource_name}. "
            f"Replacing a resource is not supported."
        )
    return target


def add_table_to_package(
    target: PackageTarget,
    df: pd.DataFrame,
    schema: dict,
    creator: Optional[dict] = None,
) -> dict:
    """Append ``df`` as a member in the format ``target.fmt`` to the ZIP and its resource to the package descriptor.

    The member is appended with ``ZIP_DEFLATED``, as ms3 writes its members. The resource is appended
    to the descriptor's ``resources``, and every other key and resource stays unchanged and in order.

    Returns:
        The new resource descriptor.

    Raises:
        DescriptorWriteError: If the member was appended but the package descriptor could not be written.
    """
    resource = make_resource_descriptor(
        name=target.resource_name,
        path=target.zip_path.name,
        schema=schema,
        fmt=target.fmt,
        innerpath=target.member,
        creator=creator,
    )
    data = table_to_text(df, target.fmt).encode("utf-8")
    target.zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target.zip_path, "a", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(target.member, data)
    try:
        if target.is_new:
            descriptor = {"name": target.package_name, "resources": [resource]}
        else:
            descriptor = target.descriptor
            descriptor.setdefault("resources", []).append(resource)
        write_descriptor(descriptor, target.descriptor_path)
    except Exception as e:
        raise DescriptorWriteError(target.member, target.zip_path, target.descriptor_path, e) from e
    return resource
