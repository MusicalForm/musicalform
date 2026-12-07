"""musicalform extract — store the form labels of TiLiA JSON exports as a Frictionless table.

Every form label of the hierarchy timelines becomes one row of the table described by the Table
Schema ``schemas/lcma_labels.schema.yaml``. The table also holds one row per marker of the timelines
named ``Cadences...`` and one row per beat of the beat timeline. ``-t`` selects these timelines
(see :data:`musicalform.table.TIMELINE_SELECTIONS`). The table is written together with its resource
descriptor, or added to a datapackage ZIP (``-z``). frictionless validates the written
table or package, and the form labels that do not parse are reported in a separate file.

The format of the tables is the suffix ``.tsv`` or ``.csv`` of ``-o`` (see :func:`parse_output`):

- no ``-o``: one TSV table per JSON file, next to the JSON file;
- ``-o .csv`` or ``-o .tsv``: one table per JSON file in that format, next to the JSON file;
- ``-o DIR/.csv`` or ``-o DIR/.tsv``: one table per JSON file in that format, in ``DIR``;
- ``-o all.csv`` or ``-o all.tsv``: one table for all JSON files;
- ``-o`` with any other path: one TSV table per JSON file, in that directory.

With ``-z``, ``-o`` may only be a bare suffix, which sets the format of the ZIP member.

Exit status:
    0  All files written, and both validations passed.
    1  All files written, and at least one errors file (schema or labels) was written.
    2  Usage error, unusable input, or a failed precondition. Nothing was written.
    3  With -z: the member was appended to the ZIP, but writing the package descriptor failed.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import pandas as pd

from musicalform.datapackage import (
    DescriptorWriteError,
    MissingDependencyError,
    PackageTarget,
    PreconditionError,
    TableFormat,
    add_table_to_package,
    errors_file_path,
    load_schema,
    make_resource_descriptor,
    musicalform_creator,
    prepare_package_target,
    require_dependencies,
    table_format,
    validate_descriptor,
    write_descriptor,
    write_table,
)
from musicalform.table import (
    FACET,
    TIMELINE_SELECTIONS,
    LabelError,
    concat_tables,
    form_label_table,
    write_label_errors,
)

EXIT_OK = 0
EXIT_ERRORS_WRITTEN = 1
EXIT_UNUSABLE = 2
EXIT_UNDESCRIBED_MEMBER = 3


@dataclass
class PieceTable:
    json_path: Path
    table: pd.DataFrame
    label_errors: list[LabelError]


@dataclass
class Output:
    """One table to write: its path, the prefix of its resource name, and the pieces it contains."""

    table_path: Path
    prefix: str
    pieces: list[PieceTable] = field(default_factory=list)

    @property
    def descriptor_path(self) -> Path:
        return self.table_path.with_suffix(".resource.json")

    @property
    def label_errors_path(self) -> Path:
        return self.table_path.parent / f"{self.prefix}.{FACET}.errors"


def _error(message: str) -> None:
    print(f"musicalform extract: error: {message}", file=sys.stderr)


TABLE_SUFFIXES = (".tsv", ".csv")


@dataclass(frozen=True)
class OutputSpec:
    """The meaning of the ``-o`` value."""

    fmt: TableFormat = "tsv"
    directory: Optional[Path] = None
    """The directory receiving one table per JSON file. None: next to each JSON file."""
    table_path: Optional[Path] = None
    """The path of one table for all JSON files. None: one table per JSON file."""

    @property
    def is_bare_suffix(self) -> bool:
        return self.directory is None and self.table_path is None


def parse_output(output: Optional[str]) -> OutputSpec:
    """Interpret the value of ``-o``.

    - ``None``: TSV tables next to each JSON file.
    - ``.tsv`` or ``.csv`` (the whole value): tables in that format next to each JSON file.
    - ``DIR/.tsv`` or ``DIR/.csv``: tables in that format in ``DIR``. ``./.csv`` names the current directory.
    - a file name with a stem and the suffix ``.tsv`` or ``.csv``: one table for all JSON files.
    - any other path: TSV tables in that directory.
    """
    if output is None:
        return OutputSpec()
    path = Path(output)
    name = path.name.lower()
    if name in TABLE_SUFFIXES:
        fmt = name[1:]
        # os.path.dirname keeps an explicit "./" that Path would normalize away
        if os.path.dirname(str(output).rstrip("/\\")) == "":
            return OutputSpec(fmt)
        return OutputSpec(fmt, directory=path.parent)
    if path.suffix.lower() in TABLE_SUFFIXES:
        return OutputSpec(table_format(path), table_path=path)
    return OutputSpec(directory=path)


def _default_corpus(json_file: Optional[str], json_dir: Optional[str]) -> str:
    if json_dir is not None:
        return Path(json_dir).resolve().name
    return Path(json_file).resolve().parent.name


def _describe_rows(df: pd.DataFrame) -> str:
    """The number of hierarchy components, markers and beats in the table, for example
    ``12 hierarchy components, 3 markers``. Kinds without rows are left out."""
    hierarchy = df[df.kind == "hierarchy"]
    counts = {
        "hierarchy components": len(hierarchy[["piece", "timeline", "level", "nth_on_level"]].drop_duplicates()),
        "markers": int((df.kind == "marker").sum()),
        "beats": int((df.kind == "beat").sum()),
    }
    return ", ".join(f"{n} {name}" for name, n in counts.items() if n)


def _plan_outputs(pieces: list[PieceTable], spec: OutputSpec) -> list[Output]:
    """One combined table for ``-o PATH.tsv|.csv``, otherwise one table per JSON file in the format ``spec.fmt``."""
    if spec.table_path is not None:
        return [Output(spec.table_path, spec.table_path.stem, list(pieces))]
    outputs = []
    for piece in pieces:
        directory = spec.directory if spec.directory is not None else piece.json_path.parent
        stem = piece.json_path.stem
        outputs.append(Output(directory / f"{stem}.{FACET}.{spec.fmt}", stem, [piece]))
    return outputs


def _report_errors(schema_valid: bool, descriptor_path: Path, n_label_errors: int, label_errors_path: Path) -> None:
    if not schema_valid:
        print(f"Schema validation failed. See {errors_file_path(descriptor_path)}")
    if n_label_errors:
        print(f"{n_label_errors} labels do not parse. See {label_errors_path}")


def write_outputs(outputs: list[Output], schema: dict, creator: dict, verbose: bool) -> int:
    """Write each table with its resource descriptor, validate it, and write or remove both errors files."""
    errors_written = False
    for output in outputs:
        df = concat_tables([piece.table for piece in output.pieces])
        label_errors = [error for piece in output.pieces for error in piece.label_errors]
        fmt = table_format(output.table_path)
        write_table(df, output.table_path, fmt)
        descriptor = make_resource_descriptor(
            name=f"{output.prefix}.{FACET}",
            path=output.table_path.name,
            schema=schema,
            fmt=fmt,
            creator=creator,
        )
        write_descriptor(descriptor, output.descriptor_path)
        n_files = len(output.pieces)
        print(
            f"Wrote {len(df)} rows ({_describe_rows(df)}) from {n_files} "
            f"file{'s' if n_files != 1 else ''} to {output.table_path}"
        )
        schema_valid = validate_descriptor(output.descriptor_path)
        labels_written = write_label_errors(label_errors, output.label_errors_path, verbose=verbose)
        _report_errors(schema_valid, output.descriptor_path, len(label_errors), output.label_errors_path)
        errors_written = errors_written or not schema_valid or labels_written
    return EXIT_ERRORS_WRITTEN if errors_written else EXIT_OK


def write_to_package(
    target: PackageTarget,
    pieces: list[PieceTable],
    schema: dict,
    creator: dict,
    verbose: bool,
) -> int:
    """Add the combined table to the datapackage ZIP, validate the package, and write the label errors file."""
    df = concat_tables([piece.table for piece in pieces])
    label_errors = [error for piece in pieces for error in piece.label_errors]
    try:
        add_table_to_package(target, df, schema, creator)
    except DescriptorWriteError as e:
        _error(str(e))
        return EXIT_UNDESCRIBED_MEMBER
    action = "Created" if target.is_new else "Updated"
    print(
        f"Appended {target.member} with {len(df)} rows ({_describe_rows(df)}) from {len(pieces)} files "
        f"to {target.zip_path}. {action} {target.descriptor_path}"
    )
    schema_valid = validate_descriptor(target.descriptor_path)
    label_errors_path = target.descriptor_path.parent / f"{target.package_name}.{FACET}.errors"
    labels_written = write_label_errors(label_errors, label_errors_path, verbose=verbose)
    _report_errors(schema_valid, target.descriptor_path, len(label_errors), label_errors_path)
    return EXIT_ERRORS_WRITTEN if (not schema_valid or labels_written) else EXIT_OK


def main(
    json_file: Optional[str] = None,
    json_dir: Optional[str] = None,
    output: Optional[str] = None,
    zip_file: Optional[str] = None,
    corpus: Optional[str] = None,
    timelines: Optional[list[str]] = None,
    verbose: bool = False,
) -> int:
    """Run ``musicalform extract`` and return its exit status.

    ``timelines`` selects the timelines from :data:`musicalform.table.TIMELINE_SELECTIONS`. Default: all of them.
    """
    if (json_file is None) == (json_dir is None):
        _error("pass exactly one of -j/--json and -d/--directory.")
        return EXIT_UNUSABLE
    timelines = list(TIMELINE_SELECTIONS) if not timelines else list(dict.fromkeys(timelines))
    unknown = [t for t in timelines if t not in TIMELINE_SELECTIONS]
    if unknown:
        _error(f"unknown timelines {', '.join(unknown)}. Choose from {', '.join(TIMELINE_SELECTIONS)}.")
        return EXIT_UNUSABLE
    wanted = f"a selected timeline ({', '.join(timelines)})"
    spec = parse_output(output)
    if zip_file is not None and not spec.is_bare_suffix:
        _error(f"-o {output}: with -z, -o takes only a suffix (.tsv or .csv).")
        return EXIT_UNUSABLE
    try:
        require_dependencies()
    except MissingDependencyError as e:
        _error(str(e))
        return EXIT_UNUSABLE

    # Input files
    if json_file is not None:
        if not Path(json_file).is_file():
            _error(f"File not found: {json_file}")
            return EXIT_UNUSABLE
        candidates = [Path(json_file)]
    else:
        if not Path(json_dir).is_dir():
            _error(f"Not a directory: {json_dir}")
            return EXIT_UNUSABLE
        candidates = sorted(Path(json_dir).rglob("*.json"))

    # Preconditions of -z
    target = None
    if zip_file is not None:
        try:
            target = prepare_package_target(zip_file, FACET, spec.fmt)
        except PreconditionError as e:
            _error(str(e))
            return EXIT_UNUSABLE

    # corpus: --corpus > package name (-z) > name of the -d directory or of the -j file's folder
    if corpus is None:
        corpus = target.package_name if target is not None else _default_corpus(json_file, json_dir)

    # Tables, built in memory before anything is written
    pieces: list[PieceTable] = []
    piece_paths: dict[str, Path] = {}
    for path in candidates:
        result = form_label_table(path, corpus=corpus, piece=path.stem, timelines=timelines)
        if result is None:
            if json_file is not None:
                _error(f"{path} is not a TiLiA export with {wanted}.")
                return EXIT_UNUSABLE
            if verbose:
                print(f"Skipping {path}: not a TiLiA export or no selected timeline.")
            continue
        if path.stem in piece_paths:
            _error(
                f"Two TiLiA exports would have the same piece identifier {path.stem!r}: "
                f"{piece_paths[path.stem]} and {path}"
            )
            return EXIT_UNUSABLE
        piece_paths[path.stem] = path
        df, label_errors = result
        pieces.append(PieceTable(path, df, label_errors))
    if not pieces:
        _error(f"No TiLiA export with {wanted} found in {json_dir}")
        return EXIT_UNUSABLE

    schema = load_schema(FACET)
    creator = musicalform_creator()
    if target is not None:
        return write_to_package(target, pieces, schema, creator, verbose)
    return write_outputs(_plan_outputs(pieces, spec), schema, creator, verbose)
