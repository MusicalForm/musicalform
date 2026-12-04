# LCMA Form Annotation Standard Specification

This document specifies how annotation labels need to be structure in order to conform to the syntax devised
at the Linz Computational Music Analysis (LCMA) group. The syntax is being encoded in Extended Backus-Naur Form (EBNF)
and [visualised](index.md) using railroad diagrams generated on https://www.bottlecaps.de/rr/ui .
The grammar is contained in the file [lcma_standard.ebnf](lcma_standard.ebnf) in this directory.

## Setup

Install the required Python packages:

```bash
pip install -r requirements.txt
```

## Validator

The command `musicalform validate` checks whether form-label expressions conform to the LCMA grammar.
It is installed with the package (`pip install musicalform`).

### Options at a glance

| Flag | Long form | Argument | Description |
|------|-----------|----------|-------------|
| `-e` | `--expression` | `STRING` | Validate a single expression passed on the command line |
| `-f` | `--file` | `FILE` | Validate a single expression contained in a text file |
| `-c` | `--csv` | `FILE` | Validate all expressions in a CSV file (must have an `expression` column) |
| `-o` | `--output` | `PATH` | Write a one-row report of `-e` or `-f` |
| `-v` | `--verbose` | — | Show detailed parse trees |

Paths in the examples are relative to the root of the repository.

### Validating a single expression (`-e`)

The parsed `AnnotationLabel` is always printed. A label that does not fit on a line of 120 characters
is broken into indented lines the way black formats a nested call.

```bash
musicalform validate -e "ant"
musicalform validate -e "theme|pd"
```

### Validating an expression from a text file (`-f`)

The file contains a single expression, for example `bi`. The parsed `AnnotationLabel` is always printed.

```bash
musicalform validate -f my_label.txt
```

### Validating expressions from a CSV file (`-c`)

The CSV file must contain at least a column named `expression`. The validator parses each expression
and adds or updates the columns `passing` (bool) and `output` (parse result or error message).
The CSV file is **modified in place**. The exit status is 0 even if expressions do not parse,
because a file of test cases can contain expressions that are meant to fail.

```bash
musicalform validate -c grammar/test_cases.csv
```

### Writing a report (`-o`)

`-o` writes a one-row report of `-e` or `-f` with the columns `passing`, `expression` and `output`.
A path ending in `.tsv` receives a tab-separated report, and a path ending in `.csv` a comma-separated one.
Any other path is a directory, which is created if needed. It receives `lcma_validation_report.csv`
for `-e` and `<stem>.report.csv` for `-f`. Without `-o`, the result is only printed.

```bash
musicalform validate -e "ant" -o reports/
# writes reports/lcma_validation_report.csv
musicalform validate -f my_label.txt -o my_report.tsv
# writes my_report.tsv, tab-separated
```

### Labels that do not parse

For each label that does not parse, the command writes the parsing history to an HTML file. This is the
file that DHParser writes in debug mode (see [Debugging with the generated parser](#debugging-with-the-generated-parser)).
Its table lists every parser call with its position in the label, and its last rows show where the parse
fails. The parser reads the label without spaces, so the columns in the messages and in the HTML file count
characters of the label without spaces.

| Option | HTML file |
|--------|-----------|
| `-e` | `expression.parse_log.html` in the current directory |
| `-f my_label.txt` | `my_label.parse_log.html` next to the text file |
| `-c cases.csv` | `cases.parse_logs/line<N>.html` next to the CSV file, where `<N>` is the line of the expression in the CSV file, counting the header as line 1 |

The error message names the HTML file. It goes to the console for `-e` and `-f`, and to the column `output`
for `-c` and for a report written with `-o`:

```console
$ musicalform validate -e "cad - cnt"
musicalform validate: error: 'cad - cnt' does not parse: column 5: Parser "Label" stopped before end, at: »cnt« Terminating parser. (columns count in 'cad-cnt', the label without spaces). Parsing history: expression.parse_log.html
```

If a label parses, the command removes an HTML file that an earlier run wrote for it. With `-c`, it
removes the old HTML files in `cases.parse_logs/` at the start, and it removes the folder if every
expression parses.

Some labels pass the grammar, but `musicalform` cannot turn them into an `AnnotationLabel`, for example
`mod [a*,b*]`, which gives one function two material positions. For these labels, the message states the
reason. Because the grammar accepts them, the command writes no HTML file for them.

If an expression of `-e` or `-f` does not parse, the command exits with status 1. Otherwise it exits with
status 0.

### Verbose output (`-v`)

`-v` prints the raw parse tree in addition to the `AnnotationLabel`. With `-c`, it prints the parse
tree of every expression.

```bash
musicalform validate -e "ant" -v
```

To extract and validate the labels of TiLiA JSON exports, use `musicalform extract`, which the
[main README](../README.md#musicalform-extract) describes.

## For developers

### TL;DR: updating the annotation standard

1. **Grammar:** edit [lcma_standard.ebnf](lcma_standard.ebnf), e.g. add the new label (with its
   abbreviation) to `SpecificFunction`, `Unit` or `FormalType`. Do not use `/regex/` literals
   (see [Generating railroad diagrams](#generating-railroad-diagrams)).
2. **Python code:** mirror the change in `src/musicalform/enums.py` by adding the member and its
   alias to the matching enum (`SpecificFunctionName`, `UnitName`, `MainType`, …):

   ```python
   middle = auto()
   mid = middle
   ```

   New syntax (operators, label structure) additionally needs handling in
   `src/musicalform/core.py` and tests in `tests/test_core.py`.
3. **Parser and diagrams:** regenerate both, then review the diff of
   `src/musicalform/cli/lcma_standardParser.py`:

   ```bash
   python grammar/update_parser.py --rr path/to/rr.war
   ```

4. **Tests:** `pytest` (or `tox` for all Python versions).
5. **Validation:** re-validate the annotation corpus from your local clone of `annotation_pilot`
   and check how the result changed:

   ```bash
   musicalform extract -d ~/annotation_pilot/TiLiA -o grammar/validation_report.csv
   ```

   The command writes the form label table (one row per form label, columns defined by
   `src/musicalform/schemas/lcma_labels.schema.yaml`) together with
   `grammar/validation_report.resource.json`. Its format differs from the report that
   `musicalform validate` wrote up to version 0.4: the columns `passing` and `output` no longer exist, and the parser
   messages of labels that do not parse are written to `grammar/validation_report.lcma_labels.errors`.
   This file exists only while some label fails to parse. Errors against the Table Schema are written
   to `grammar/validation_report.resource.errors`. The command needs
   `pip install "musicalform[datapackage]"`.

6. **Commit** everything together with a [conventional commit](https://www.conventionalcommits.org/)
   message and push to `development` (or open a PR against it):
   - `feat(grammar): adds the term contrasting middle` for new labels or syntax
   - `fix(grammar): …` for corrections
   - `chore(validation): updates validation_report.csv for annotation_pilot@<commit>` for
     report-only updates

   Release Please only picks up `feat` and `fix` commits (and breaking changes) for releases;
   see [Workflow](../README.md#workflow).
7. **Release:** merge `development` into `main` (no squash merge). Release Please then opens (or
   updates) a release PR against `main` that bumps the version in `pyproject.toml` and updates
   `CHANGELOG.md`. Merging it creates the tag and the GitHub release; afterwards, merge `main`
   back into `development`. To also publish to PyPI, run `tox -e build` and `tox -e publish`
   (see [Release Process](../README.md#release-process)).
8. **Guidelines repository:** commit the new submodule pointer in the parent repository with
   `git add musicalform` and `git commit`.

### Pre-commit hooks

Before making changes to the validator or other Python code, install the pre-commit hooks:

```bash
pre-commit install
```

This enables automatic formatting (black, isort) and linting (flake8) checks on every commit.

### Regenerating the parser

The parser (`lcma_standardParser.py`) is auto-generated from the EBNF grammar by
[DHParser](https://gitlab.lrz.de/badw-it/DHParser). After modifying `lcma_standard.ebnf`,
regenerate the parser and install it into the package with:

```bash
python grammar/update_parser.py
```

This does the same as `dhparser lcma_standard.ebnf` and then moves the generated parser to
`src/musicalform/cli/lcma_standardParser.py`, the copy that `musicalform validate` actually uses.
Only the `PARSER SECTION` is regenerated; the editable sections (preprocessor, AST
transformations, compiler) are preserved. Always review the diff before committing.

### Debugging with the generated parser

The generated parser can be run directly on text files to inspect parse trees and produce
detailed log files for debugging. It requires a text file containing a single expression
(it does not accept expressions on the command line). Pass `-d` to enable debug mode, which
writes log files to the `LOGS/` subdirectory:

```bash
python lcma_standardParser.py -d test_symbol
```

This produces several files in `LOGS/`, of which `LOGS/test_symbol_parser.log.html` is the most
useful: it shows the step-by-step parsing trace as an interactive HTML document, making it easy
to pinpoint where and why a parse fails.

`musicalform validate` writes the same HTML file for each label that does not parse
(see [Labels that do not parse](#labels-that-do-not-parse)). `validate` removes the spaces from the
label before parsing it. The generated parser reads the label with its spaces, so a label with spaces
can fail in the generated parser although `validate` accepts it.

Additional flags:

| Flag | Description |
|------|-------------|
| `-d` | Enable debug mode (write logs to `LOGS/`) |
| `-v` | Verbose output |
| `-f` | Write output even if errors occurred |
| `-o DIR` | Output directory for batch processing |
| `-s FMT` | Serialization format(s) for the output |

You can also batch-process multiple files or an entire directory:

```bash
python lcma_standardParser.py -d -o out/ file1.txt file2.txt
python lcma_standardParser.py -d -o out/ test_files_dir/
```

### Generating railroad diagrams

The railroad diagrams in [index.md](index.md) and `diagram/` are generated by
[RR](https://github.com/GuntherRademacher/rr). `update_parser.py` can regenerate them along with
the parser if you pass the path to `rr.war`:

```bash
python grammar/update_parser.py --rr path/to/rr.war
```

`rr.war` is available from Maven Central, e.g.
[rr-webapp-2.6.war](https://repo1.maven.org/maven2/de/bottlecaps/rr/rr-webapp/2.6/rr-webapp-2.6.war),
and requires Java 11 or newer. If the `java` on your `PATH` is older, pass a newer one with
`--java path/to/java`.

RR only understands W3C-style EBNF, so the script drops DHParser's `~` markers (outside of
string literals and character classes) from a temporary copy of the grammar. For the same
reason, `lcma_standard.ebnf` must not use DHParser's `/regex/` literals; use character classes
and alternatives instead. Keep in mind that DHParser is a PEG parser, which does not backtrack
into optional elements: `[2-9]? '2nd'` would not match `2nd`.
