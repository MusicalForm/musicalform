"""Validate LCMA form-annotation labels against the current grammar.

This script is the thin wrapper kept in the grammar/ directory for backward
compatibility. All domain objects (dataclasses, enumerations) come from
the musicalform library.
"""

from __future__ import annotations

import sys

# All domain objects now come from the musicalform library.
from musicalform import (  # noqa: F401 — re-exported for backwards compatibility
    MAIN_TO_SUBTYPES,
    AnnotationLabel,
    CertaintyName,
    FancyStrEnum,
    FormalType,
    FormLabel,
    FunctionalTransformation,
    FunctionSpecificity,
    GenericFunction,
    MainType,
    MaterialOperator,
    MaterialReferences,
    PlaceholderLabel,
    PlaceholderName,
    References,
    ReferenceSentinel,
    ReferencingLabel,
    SingleFunction,
    SingleReference,
    SpecificFunction,
    SpecificFunctionName,
    SubType,
    TransformationalReferences,
    UnitName,
)

# The parsing pipeline comes from musicalform.cli.validate and musicalform.utils.
from musicalform.cli.validate import (  # noqa: F401 — re-exported for backwards compatibility
    _resolve_single_output,
    _validate_and_report,
    main,
    parse_args,
    parse_csv_file,
    parse_expression_as_dict,
    parse_expression_as_objects,
    parse_file,
    parse_file_as,
    parse_file_as_dict,
    parse_file_as_objects,
    parse_tree,
)
from musicalform.utils import parse_expression, parse_expression_as  # noqa: F401 — re-exported


def run() -> int:
    """Run ``musicalform validate`` with the arguments of this script."""
    from musicalform.cli.main import run as cli_run

    return cli_run(["validate", *sys.argv[1:]])


if __name__ == "__main__":
    sys.exit(run())
