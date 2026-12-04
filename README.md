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

# Validate all expressions in a CSV (column: 'expression')
musicalform validate -c annotations.csv

# Verbose mode (show parse trees)
musicalform validate -e "bi" -v
```

### `musicalform extract`

The `extract` command reads TiLiA JSON exports, validates every form label of their hierarchy
timelines, and stores the labels as a table with one row per form label. The table is described by
a [Frictionless](https://frictionlessdata.io/) resource descriptor that embeds the Table Schema
`src/musicalform/schemas/lcma_labels.schema.yaml`. The command needs the optional dependencies
frictionless and PyYAML:

```bash
pip install "musicalform[datapackage]"
```

```bash
# One TiLiA export: writes piece.lcma_labels.tsv and piece.lcma_labels.resource.json next to it
musicalform extract -j piece.json

# All TiLiA exports under a directory, one table per export in reports/
musicalform extract -d data/ -o reports/

# All TiLiA exports under a directory, combined in one table (all.tsv and all.resource.json)
musicalform extract -d data/ -o all.tsv

# Add the combined table to the datapackage written by `ms3 transform`
musicalform extract -d data/ -z annotation_pilot.zip

# Set the value of the corpus column and report skipped files and label errors on the console
musicalform extract -d data/ -o all.tsv --corpus my_corpus -v
```

`-d` searches the directory recursively for `*.json` files and skips files that are not TiLiA
exports or have no hierarchy timeline. The `piece` column holds the file name without its extension,
so two exports with the same file name under one directory are an error. The `corpus` column holds
the value of `--corpus`, or else the package name with `-z`, or else the name of the `-d` directory
or of the folder that contains the `-j` file.

The table has one row per form label. A label that joins several form labels with `-`, such as
`cad - cont`, gives one row for each of them, numbered from 0 in the column `interpretation`. Because
TiLiA's JSON exports contain no unit identifiers, a unit is addressed by `timeline`, `level` and
`nth_on_level`. Level 1 is the bottom level of the hierarchy. `nth_on_level` counts the units of
one level of one timeline from 0 in order of start time. The primary key is `corpus`, `piece`,
`timeline`, `level`, `nth_on_level` and `interpretation`. The column `component_id` is reserved for
TiLiA's unit identifiers and stays empty for now. Within a timeline, the rows are ordered by start
time in seconds, and units with the same start time from the highest level down, so that a unit
comes before the units it contains. The column descriptions are in
`src/musicalform/schemas/lcma_labels.schema.yaml`.

Output files:

- Without `-o`, each export gets `<stem>.lcma_labels.tsv` and `<stem>.lcma_labels.resource.json`
  next to it. With `-o DIR`, these files are written to DIR.
- With `-o PATH.tsv` or `-o PATH.csv`, all exports are combined in one table, described by
  `PATH.resource.json`. A `.csv` path gives a comma-separated file; all other tables are
  tab-separated.
- With `-z ZIP`, all exports are combined in one table, which is appended to ZIP as the member
  `<package name>.lcma_labels.tsv`. Its resource is appended to the package descriptor
  `<ZIP stem>.datapackage.json` in the same folder. If ZIP does not exist, ZIP and package descriptor
  are created. The command stops before writing anything if the ZIP exists without a package
  descriptor, or if the member or the resource exists already.

Validation can write two errors files next to the descriptor. Each is removed when a later run finds
no errors of its kind.

- **Schema errors** (`<descriptor name>.errors`, for example `all.resource.errors` or
  `annotation_pilot.datapackage.errors`): frictionless validates the table, or with `-z` the whole
  package, against its schema. The file has ms3's format and starts with the command that reproduces
  the validation, `frictionless validate <descriptor>`.
- **Label errors** (`<stem>.lcma_labels.errors`, where `<stem>` is the JSON file's stem in per-file
  output and the stem of PATH with `-o PATH.tsv`; with `-z`, `<package name>.lcma_labels.errors`):
  one entry per hierarchy unit whose label does not parse, with piece, timeline, level, nth_on_level, label,
  and the parser message. Such a unit has a single row in the table, with empty label columns after
  `label`.

File names keep the stem as it is. The `name` of a resource is `<stem>.lcma_labels` made valid for
Frictionless, which allows lowercase ASCII letters, digits, and `-._/`. For example, the table
`D790ländler07.lcma_labels.tsv` is described by the resource `d790l_ndler07.lcma_labels`, and its
label errors file is `D790ländler07.lcma_labels.errors`.

The exit status is 0 if both validations pass and 1 if an errors file was written. Status 2 means
a usage error, unusable input, or a failed precondition. In these cases the command writes no files.
Status 3 means that the member was appended to the ZIP but the package descriptor could not be
written; the message names the member that is now undescribed.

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
