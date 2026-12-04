"""musicalform validate — CLI for validating LCMA form-annotation labels.

This module is the entry point for the `musicalform validate` command.
It imports all domain objects from the musicalform library and provides
the validation logic for expressions, files, and CSVs. TiLiA JSON exports
are handled by `musicalform extract` (see `musicalform.cli.extract`).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from pprint import pprint
from typing import Optional

import pandas as pd
from DHParser import RootNode

# NOTE: lcma_standardParser.py lives alongside this file in the cli/ package.
from musicalform.cli.main import expand_path

# All domain objects come from the musicalform library.
from musicalform.core import AnnotationLabel
from musicalform.utils import parse_expression, parse_expression_as_dict

VERBOSE = False


# ---------------------------------------------------------------------------
# Parse tree -> AnnotationLabel
# ---------------------------------------------------------------------------


def parse_tree(tree: dict) -> AnnotationLabel:
    if VERBOSE:
        pprint(tree, sort_dicts=False)
    return AnnotationLabel.from_parse(tree)


# ---------------------------------------------------------------------------
# Raw parse functions (DHParser -> dict -> objects)
# ---------------------------------------------------------------------------


def read_label_file(file) -> str:
    """The form label stored in a text file, without surrounding whitespace."""
    with open(file, "r", encoding="utf-8") as f:
        return f.read().strip()


def parse_file(file) -> RootNode:
    """Parse the form label in a text file exactly as the same label passed as an expression."""
    return parse_expression(read_label_file(file))


def parse_file_as(file, format):
    result = parse_file(file)
    return result.serialize(format)


def parse_file_as_dict(file) -> dict:
    json_str = parse_file_as(file, "jsondict")
    tree = json.loads(json_str)
    return tree


def parse_file_as_objects(file="test_symbol") -> AnnotationLabel:
    tree_dict = parse_file_as_dict(file)
    return parse_tree(tree_dict)


def parse_expression_as_objects(exp: str) -> AnnotationLabel:
    tree_dict = parse_expression_as_dict(exp)
    return parse_tree(tree_dict)


# ---------------------------------------------------------------------------
# CSV processing
# ---------------------------------------------------------------------------


def parse_csv_file(csv_file: str):
    # Load the CSV file
    try:
        df = pd.read_csv(csv_file)
    except Exception as e:
        raise ValueError(f"Error loading CSV file: {e}")

    if "expression" not in df.columns:
        raise ValueError("CSV file must contain an 'expression' column")

    if "passing" not in df.columns:
        df["passing"] = pd.Series([False] * len(df), dtype=bool)
    else:
        df["passing"] = df["passing"].astype(bool)
    if "output" not in df.columns:
        df["output"] = ""
    else:
        df["output"] = df["output"].astype(str)

    for idx, row in df.iterrows():
        expression = row["expression"]
        try:
            parsed_result = parse_expression_as_objects(expression)
            df.at[idx, "passing"] = True
            df.at[idx, "output"] = str(parsed_result)
        except Exception as e:
            df.at[idx, "passing"] = False
            df.at[idx, "output"] = str(e)

    df.to_csv(csv_file, index=False, lineterminator="\n")
    passing = df.passing.sum()
    failing = len(df) - passing
    print(f"Processed {len(df)} expressions: {passing} passed, {failing} failed. Results saved to {csv_file}")


# ---------------------------------------------------------------------------
# Argument dispatch
# ---------------------------------------------------------------------------

DEFAULT_REPORT_NAME = "lcma_validation_report.csv"


def _resolve_single_output(
    output: Optional[str | Path],
    default_stem: Optional[str] = None,
) -> Optional[Path]:
    """Resolve -o for single-expression modes (-e, -f).

    Returns None if no output was requested, otherwise the resolved Path.
    """
    if output is None:
        return None
    output = Path(output)
    if output.suffix.lower() in (".csv", ".tsv"):
        return output
    output.mkdir(parents=True, exist_ok=True)
    name = (default_stem + ".report.csv") if default_stem else DEFAULT_REPORT_NAME
    return output / name


def _separator(path: Path) -> str:
    """Tab for a .tsv path, comma otherwise."""
    return "\t" if path.suffix.lower() == ".tsv" else ","


def _validate_and_report(
    expression: str,
    output_path: Path,
) -> None:
    """Validate a single expression and write a one-row report, tab-separated for .tsv and comma-separated otherwise."""
    try:
        parsed_result = parse_expression_as_objects(expression)
        passing = True
        result_str = str(parsed_result)
    except Exception as e:
        passing = False
        result_str = str(e)

    df = pd.DataFrame([{"passing": passing, "expression": expression, "output": result_str}])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, sep=_separator(output_path), index=False, lineterminator="\n")
    status = "passed" if passing else "FAILED"
    print(f"Expression {status}. Report saved to {output_path}")


def _parse_and_print(expression: str, source: str) -> bool:
    """Print the parsed label, or an error message if the expression does not parse. Returns whether it parses."""
    try:
        parsed = parse_expression_as_objects(expression)
    except Exception as e:
        print(f"musicalform validate: error: {source} does not parse: {e}", file=sys.stderr)
        return False
    pprint(parsed, sort_dicts=False)
    return True


def main(
    expression: Optional[str] = None,
    txt_file: Optional[str] = None,
    csv_file: Optional[str] = None,
    output: Optional[str] = None,
    verbose: bool = False,
) -> int:
    """Run ``musicalform validate``. Returns 0 if every expression of -e and -f parses, otherwise 1."""
    global VERBOSE
    VERBOSE = verbose
    if all(arg is None for arg in (expression, txt_file, csv_file)):
        raise ValueError("At least one argument must be provided.")

    all_parse = True
    if expression:
        all_parse = _parse_and_print(expression, repr(expression)) and all_parse
        out_path = _resolve_single_output(output)
        if out_path:
            _validate_and_report(expression, out_path)
    if txt_file:
        file_expression = read_label_file(txt_file)
        all_parse = _parse_and_print(file_expression, str(txt_file)) and all_parse
        out_path = _resolve_single_output(output, default_stem=Path(txt_file).stem)
        if out_path:
            _validate_and_report(file_expression, out_path)
    if csv_file:
        parse_csv_file(csv_file)
    return 0 if all_parse else 1


def parse_args():
    parser = argparse.ArgumentParser(description="Test an expression against the current grammar.")
    parser.add_argument("-e", "--expression", help="A string expressing a form label.")
    parser.add_argument("-f", "--file", type=expand_path, help="A text file containing a form label.")
    parser.add_argument(
        "-c",
        "--csv",
        type=expand_path,
        help="A CSV file containing at least the column 'expression'. The script will iterate over the expressions "
        "and (add and) update the columns 'passing' and 'output'. The CSV file will be modified and overwritten!",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=expand_path,
        help="Output path for the report of -e or -f. If a .csv/.tsv filepath, used as the output file. "
        "If a directory, the report is placed there with an automatic name. "
        "No CSV output unless -o is specified.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Show detailed parse trees during validation.",
    )
    args = parser.parse_args()
    if all(arg is None for arg in (args.expression, args.file, args.csv)):
        parser.print_help()
        sys.exit(0)
    return args


def run() -> int:
    args = parse_args()
    return main(
        expression=args.expression,
        txt_file=args.file,
        csv_file=args.csv,
        output=args.output,
        verbose=args.verbose,
    )


if __name__ == "__main__":
    sys.exit(run())
