# musicalform

A Python library and infrastructure for modelling musical form.

[![PyPI version](https://img.shields.io/pypi/v/musicalform.svg)](https://pypi.org/project/musicalform/)
[![Python versions](https://img.shields.io/pypi/pyversions/musicalform.svg)](https://pypi.org/project/musicalform/)
[![License: Unlicense](https://img.shields.io/badge/license-Unlicense-blue.svg)](https://unlicense.org/)

---

## Installation

```bash
pip install musicalform
```

**Requirements:** Python 3.11+, DHParser 1.8.3+

---

## CLI

### `musicalform validate`

The `validate` command tests LCMA form-annotation labels against the current grammar:

```bash
# Validate a single expression
musicalform validate -e "bi"

# Validate a text file
musicalform validate -f my_label.txt

# Validate all expressions in a CSV (column: 'expression'); adds 'passing' and 'output' in place
musicalform validate -c annotations.csv

# Also write a one-row report of -e or -f to a CSV file
musicalform validate -e "bi" -o report.csv

# Verbose mode (show parse trees)
musicalform validate -e "bi" -v
```

For each label that does not parse, `validate` writes the parser's history to an HTML file and names the file
in the error message. The last rows of its table show where the parse fails. The
[grammar README](grammar/README.md#labels-that-do-not-parse) describes where the files go.

`musicalform extract` reads and validates the labels of TiLiA exports, which `validate -j/-d` did up to version 0.4.

### `musicalform extract`

The `extract` command reads TiLiA JSON exports and validates every form label of their hierarchy timelines.
It writes a table with one row per form label, described by a [Frictionless](https://frictionlessdata.io/) resource descriptor.
The table also holds one row per marker of the timelines named `Cadences...` and one row per beat of the beat timeline.
It needs optional dependencies: `pip install "musicalform[datapackage]"`.

```bash
musicalform extract -j piece.json                      # piece.lcma_labels.tsv next to piece.json
musicalform extract -d data/ -o reports/               # one table per export in reports/
musicalform extract -d data/ -o all.tsv                # one table for all exports
musicalform extract -d data/ -z annotation_pilot.zip   # add that table to an ms3 datapackage
musicalform extract -d data/ -z annotation_pilot.zip -o .csv   # the same, as a CSV member
musicalform extract -d data/ -o all.tsv --corpus my_corpus -v
musicalform extract -d data/ -o all.tsv -t form cadences   # without the beat rows
```

`-t` selects the timelines: `form` (all hierarchy timelines), `cadences` (marker timelines whose name starts with `Cadences`) and `measures` (the beat timeline).
The default is all three.

| Option | Table | Descriptor |
|---|---|---|
| none | `<stem>.lcma_labels.tsv` next to each JSON file | `<stem>.lcma_labels.resource.json` next to each JSON file |
| `-o .csv` | `<stem>.lcma_labels.csv` next to each JSON file | `<stem>.lcma_labels.resource.json` next to each JSON file |
| `-o DIR` | `DIR/<stem>.lcma_labels.tsv` | `DIR/<stem>.lcma_labels.resource.json` |
| `-o DIR/.csv` | `DIR/<stem>.lcma_labels.csv` | `DIR/<stem>.lcma_labels.resource.json` |
| `-o PATH.tsv`, `-o PATH.csv` | `PATH.tsv` or `PATH.csv`, one table for all exports | `PATH.resource.json` |
| `-z ZIP` | member `<package name>.lcma_labels.tsv` appended to ZIP | resource appended to `<ZIP stem>.datapackage.json` |
| `-z ZIP -o .csv` | member `<package name>.lcma_labels.csv` appended to ZIP | resource appended to `<ZIP stem>.datapackage.json` |
| `-z ZIP`, ZIP missing | new ZIP with the member | new `<ZIP stem>.datapackage.json` |
| `-z ZIP`, member (`.tsv` or `.csv`) or resource exists | nothing, exit status 2 | unchanged |

With `-z`, `-o` takes only the bare suffix `.tsv` or `.csv`. `-o ./.csv` writes the tables to the current directory.

The column `kind` is `hierarchy`, `marker` or `beat`.
A hierarchy row holds one form label, so a label such as `cad - cont` gives one row per interpretation.
The rows of a hierarchy timeline are ordered by start time, and components with the same start time from the highest level down.
Level 1 is the bottom level.
Marker and beat rows leave the hierarchy and label columns empty and fill `time`, `measure`, `beat` and `measure_index`.
Marker labels are not validated.
The column `alternative` of a marker row is 0 for `Cadences`, 1 for `Cadences (Alternative)` and 2 for `Cadences (Alternative2)`.
`measure_index` counts the measures in playing order, so repeated measures get a new index.
In a pickup measure, `beat` counts as in a full measure: a one-beat pickup in 3/4 is beat 3.
The primary key is `corpus, piece, timeline, level, nth_on_level, interpretation, time`.
`component_id` stays empty for now.

Measure and beat numbers come from the layout of the beat timeline, because TiLiA exports before version 0.7.7 number the last beats of the final measure wrongly.
For the same reason, `extract` recomputes `start_measure`, `start_beat`, `end_measure`, `end_beat` and `length_in_measures` of hierarchy components with the rules of TiLiA 0.7.7.
The columns are described in [`src/musicalform/schemas/lcma_labels.schema.yaml`](src/musicalform/schemas/lcma_labels.schema.yaml).

Errors files are written next to the descriptor and removed when a later run finds no errors of their kind:

- Schema errors, `<descriptor stem>.errors` (for example `all.resource.errors`): frictionless validation of the table or package, in ms3's format.
- Label errors, `<stem>.lcma_labels.errors` (with `-z`: `<package name>.lcma_labels.errors`): the labels that do not parse, with the parser message.

| Exit status | Meaning |
|---|---|
| 0 | All files written, and both validations passed. |
| 1 | All files written, and at least one errors file was written. |
| 2 | Usage error, unusable input or failed precondition. Nothing was written. |
| 3 | With `-z`: the member was appended to the ZIP, but the package descriptor could not be written. |

`piece` is the stem of the JSON file. `corpus` is the value of `--corpus`, or else the package name with `-z`, or else the name of the `-d` directory or of the folder that contains the `-j` file.

---

## Development

### Getting Started

```bash
git clone <repo-url>
cd musicalform

# Install in editable mode with dev dependencies
pip install -e ".[dev]"

# Install pre-commit hooks
pre-commit install
```

### Running Tests and Checks

```bash
# Run tests for all supported Python versions
tox

# Run tests for a specific Python version
tox -e py311
tox -e py312

# Or use pytest directly
pytest

# Run linters
tox -e lint

# Run type checking
tox -e typecheck
```

### Workflow

All pull requests should target the **`development`** branch. Commits follow [conventional commit](https://www.conventionalcommits.org/) format, which enables semantic versioning:

| Commit Message | Version Bump | Emoji |
|---|---|---|
| `feat: add new feature` | Minor (0.x.0) | ✨ |
| `fix: resolve issue` | Patch (0.0.x) | 🐛 |
| `BREAKING CHANGE: description` | Major (x.0.0) | ⚠️ |
| `docs: update documentation` | No release | 📚 |
| `refactor: reorganize code` | No release | ♻️ |
| `test: add tests` | No release | ✅ |
| `perf: improve performance` | No release | ⚡ |
| `chore: maintenance tasks` | No release | 🔧 |

### Release Process

To prepare a release, merge `development` into `main` (with a merge commit or fast-forward, not a
squash merge, so that the individual commits end up in the changelog). When commits are pushed to
`main`, [Release Please](https://github.com/googleapis/release-please) automatically:

1. Analyzes conventional commit messages
2. Creates a PR against `main` with bumped version in `pyproject.toml` and updated `CHANGELOG.md`
3. When merged, creates a GitHub Release

After the release, merge `main` back into `development` so that it contains the version bump.

To publish to PyPI after a release is created:

```bash
# Build the package
tox -e build

# Publish to PyPI (requires TWINE_API_TOKEN in environment)
tox -e publish
```

Check your version at any time with:

```bash
musicalform --version
```

---

## License

This project is released into the public domain under the [Unlicense](https://unlicense.org/).
See [LICENSE](LICENSE) for details.
