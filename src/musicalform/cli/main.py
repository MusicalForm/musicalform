"""Top-level entry point for the `musicalform` command-line interface.

Dispatches subcommands:
    musicalform validate [...]   — validate LCMA form-annotation labels (expressions, files, CSVs)
    musicalform extract  [...]   — store the form labels of TiLiA JSON exports as a Frictionless table
    musicalform convert  [...]   — convert TiLiA JSON exports to per-timeline CSVs

`run` returns the exit status of the subcommand (only `extract` returns a non-zero status).
"""

from __future__ import annotations

import argparse
import os
import sys

from musicalform import __version__


def expand_path(value: str) -> str:
    """Expand a leading ``~`` in a path argument.

    Shells like PowerShell and cmd.exe pass ``~`` through literally to external programs.
    """
    return os.path.expanduser(value)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="musicalform",
        description="musicalform: tools for LCMA musical form annotation.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="subcommand", metavar="SUBCOMMAND")
    subparsers.required = True

    # ---- validate subcommand ------------------------------------------------
    validate_parser = subparsers.add_parser(
        "validate",
        help="Validate LCMA form-annotation labels against the current grammar.",
        description="Test expressions, files, or CSVs against the current grammar. For each label that does "
        "not parse, the parser's history is written to an HTML file whose last rows show where the parse fails: "
        "expression.parse_log.html in the current directory for -e, <file>.parse_log.html next to the file for -f, "
        "and <csv>.parse_logs/line<N>.html next to the CSV file for -c. To extract and validate the labels of TiLiA "
        "JSON exports, use 'musicalform extract'.",
    )
    validate_parser.set_defaults(print_help=validate_parser.print_help)
    validate_parser.add_argument("-e", "--expression", help="A string expressing a form label.")
    validate_parser.add_argument("-f", "--file", type=expand_path, help="A text file containing a form label.")
    validate_parser.add_argument(
        "-c",
        "--csv",
        type=expand_path,
        help="A CSV file with an 'expression' column. The 'passing' and 'output' columns are "
        "added/updated in-place.",
    )
    validate_parser.add_argument(
        "-o",
        "--output",
        type=expand_path,
        help="Output path for a one-row report of -e or -f. A .tsv path receives a tab-separated report, a "
        ".csv path a comma-separated one. Any other path is a directory that receives an auto-named .csv "
        "report. Without -o, the result is only printed.",
    )
    validate_parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Show parse trees.",
    )

    # ---- extract subcommand -------------------------------------------------
    extract_parser = subparsers.add_parser(
        "extract",
        help="Store the form labels of TiLiA JSON exports as a Frictionless table and validate them.",
        description="Reads the hierarchy timelines of TiLiA JSON exports and writes one row per form label "
        "to a table described by the Table Schema lcma_labels. The table also holds one row per marker of the "
        "timelines named 'Cadences...' and one row per beat of the beat timeline; -t selects the timelines. "
        "The column 'kind' tells hierarchy, marker and beat rows apart. Only form labels are validated. "
        "The table is written with its resource "
        "descriptor, or added to a datapackage ZIP with -z. The suffix .tsv or .csv given to -o sets the "
        "format of the table. frictionless validates the result; schema "
        "errors are written to '<descriptor stem>.errors', and form labels that do not parse to "
        "'<stem>.lcma_labels.errors' (with -z: '<package name>.lcma_labels.errors'). Exit status: 0 if "
        "both validations pass, 1 if an errors file was "
        "written, 2 for a usage error, unusable input or a failed precondition, 3 if the table was appended "
        "to the ZIP but the package descriptor could not be written. With status 2, no file is written. "
        'Requires the optional dependencies: pip install "musicalform[datapackage]".',
    )
    extract_parser.set_defaults(print_help=extract_parser.print_help)
    extract_input = extract_parser.add_mutually_exclusive_group()
    extract_input.add_argument(
        "-j",
        "--json",
        type=expand_path,
        help="One TiLiA JSON export. All of its timelines selected by -t are included.",
    )
    extract_input.add_argument(
        "-d",
        "--directory",
        type=expand_path,
        help="A directory that is searched recursively for *.json files. Files that are not TiLiA exports "
        "or have no timeline selected by -t are skipped. Two exports with the same file name are an error.",
    )
    extract_parser.add_argument(
        "-t",
        "--timelines",
        nargs="+",
        choices=["form", "cadences", "measures"],
        metavar="TIMELINE",
        help="The timelines to include: 'form' for all hierarchy timelines, 'cadences' for the marker "
        "timelines whose name starts with 'Cadences', 'measures' for the beat timeline. Marker and beat rows "
        "receive time, measure, beat and measure_index from the beat timeline. Marker rows receive the number of "
        "their alternative timeline in the column alternative, 0 for 'Cadences' and 1 for 'Cadences (Alternative)'. "
        "Default: all three.",
    )
    extract_parser.add_argument(
        "-o",
        "--output",
        type=expand_path,
        help="Where to write the tables, and in which format. A file name with the suffix .tsv or .csv, "
        "such as all.tsv, receives one table for all input files, with the descriptor all.resource.json. "
        "The bare suffix .tsv or .csv sets only the format: each JSON file receives "
        "'<stem>.lcma_labels.tsv' or '<stem>.lcma_labels.csv' and '<stem>.lcma_labels.resource.json' "
        "next to it. DIR/.tsv or DIR/.csv writes these files to DIR in that format. Any other path is a "
        "directory that receives these files as .tsv. Default: .tsv tables next to each JSON file. "
        "With -z, -o takes only a suffix (.tsv or .csv), which sets the format of the ZIP member.",
    )
    extract_parser.add_argument(
        "-z",
        "--zip",
        type=expand_path,
        help="Add one table for all input files to this datapackage ZIP as the member "
        "'<package name>.lcma_labels.tsv', or '<package name>.lcma_labels.csv' with -o .csv, and its "
        "resource to the package descriptor '<ZIP stem>.datapackage.json' next to the ZIP. If the ZIP "
        "does not exist, ZIP and descriptor are created. If the ZIP already holds the member in either "
        "format, or the descriptor already holds the resource '<package name>.lcma_labels', the command "
        "stops with an error. With -z, -o takes only a suffix (.tsv or .csv).",
    )
    extract_parser.add_argument(
        "--corpus",
        metavar="NAME",
        help="Value of the 'corpus' column. Default: the package name with -z, otherwise the name of "
        "the -d directory or of the folder containing the -j file.",
    )
    extract_parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Report skipped files and print each label error to the console as well.",
    )

    # ---- convert subcommand -------------------------------------------------
    convert_parser = subparsers.add_parser(
        "convert",
        help="Convert TiLiA JSON exports into per-timeline CSVs ready for re-import.",
        description="Each JSON file is split into one CSV per timeline; multiple timelines "
        "of the same kind are numbered. Default columns match what TiLiA imports.",
    )
    convert_parser.set_defaults(print_help=convert_parser.print_help)
    convert_parser.add_argument(
        "-j",
        "--json",
        type=expand_path,
        help="A TiLiA JSON file with 'timelines' as its first top-level key.",
    )
    convert_parser.add_argument(
        "-d",
        "--directory",
        type=expand_path,
        help="A directory to recursively scan for TiLiA JSON files.",
    )
    convert_parser.add_argument(
        "-o",
        "--output",
        type=expand_path,
        help="Output folder for the generated CSVs. Default: next to each JSON file.",
    )
    convert_parser.add_argument(
        "-a",
        "--all-columns",
        action="store_true",
        help="Keep all non-empty columns instead of filtering to the TiLiA-import set.",
    )
    convert_parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Print information about skipped files.",
    )

    return parser


def run(argv: list[str] | None = None) -> int:
    parser = build_parser()
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        parser.print_help()
        return 0
    args = parser.parse_args(argv)

    if args.subcommand == "validate":
        if all(arg is None for arg in (args.expression, args.file, args.csv)):
            args.print_help()
            return 0
        from musicalform.cli.validate import main as validate_main

        return validate_main(
            expression=args.expression,
            txt_file=args.file,
            csv_file=args.csv,
            output=args.output,
            verbose=args.verbose,
        )
    elif args.subcommand == "extract":
        if args.json is None and args.directory is None:
            args.print_help()
            return 0
        from musicalform.cli.extract import main as extract_main

        return extract_main(
            json_file=args.json,
            json_dir=args.directory,
            output=args.output,
            zip_file=args.zip,
            corpus=args.corpus,
            timelines=args.timelines,
            verbose=args.verbose,
        )
    elif args.subcommand == "convert":
        if args.json is None and args.directory is None:
            args.print_help()
            return 0
        from musicalform.cli.convert import main as convert_main

        convert_main(
            json_file=args.json,
            json_dir=args.directory,
            output=args.output,
            all_columns=args.all_columns,
            verbose=args.verbose,
        )
    return 0


if __name__ == "__main__":
    sys.exit(run())
