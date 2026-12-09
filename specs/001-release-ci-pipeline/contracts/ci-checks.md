# Contract: CI checks

Defines what runs, when, and which results block. Job names are the status-check names other
settings (branch ruleset, release workflow) depend on — renaming one is a breaking change to
this contract.

## GitHub Actions — `.github/workflows/ci.yml`

**Triggers**: `pull_request` (any branch → `main`), `push` to `main`, `workflow_call` (from
`release.yml`, no inputs, no secrets except `CODECOV_TOKEN` inherited, unused on calls).

**Permissions**: `contents: read` (workflow level); no job elevates.

**Concurrency**: group `ci-<workflow>-<head_ref or run_id>`, `cancel-in-progress: true`
(cancels superseded PR runs only — FR-006).

| Job (check name) | Runs | Python | Blocking | Requirement |
|---|---|---|---|---|
| `lint-changed` | black --check, isort --check-only, flake8, mypy --follow-imports=silent on changed `*.py` (excl. ANTLR output) | 3.14 | Yes | FR-002 |
| `lint-all` | same tools on `src/fhirpath tests scripts` | 3.14 | Only when repo variable `LINT_ALL_BLOCKING == 'true'` (required from 1.1.0) | FR-002 |
| `matrix-check` | `release_tools.py check-matrix` | 3.14 | Yes | FR-007 |
| `test (3.14)` | full pytest suite incl. Docker ES/PG search tests, coverage | 3.14 | Yes | FR-001 |
| `test (3.15)` | full pytest suite | 3.15 | Yes | FR-001 |
| `test (3.16)` | full pytest suite | 3.16 pre-release | No (`continue-on-error`) | FR-001 |
| `docs` | `sphinx-build -W --keep-going -b html docs docs/_build/html` | 3.14 | Yes | FR-017 |
| `build` | `python -m build`, `twine check --strict dist/*` | 3.14 | Yes | Gate 2 |
| `ci-success` | `if: always()`; fails unless every blocking job above concluded `success` | — | **The required check** | FR-004 |

**Coverage**: `test (3.14)` uploads `coverage.xml` to Codecov only on `push` to `main` (FR-005).

**Failure messages**: the test job's image-pull step fails with
`Search service image <image> could not be pulled` before pytest runs (spec edge case).

## Travis CI — `.travis.yml`

**Triggers**: Travis defaults (PRs and branch pushes); *Auto cancel PR builds* enabled in
settings (FR-006).

| Job | Python | Blocking (on Travis) | Affects GitHub merge/release |
|---|---|---|---|
| test | 3.14 | Yes | No (informational, FR-004) |
| test | 3.15 (or `3.15-dev` until images ship it) | Yes | No |
| test | 3.16-dev | `allow_failures` | No |

Runs `pip install -e .[test]` then `pytest --tb=native -v tests`. No lint, no coverage upload.

## Invariants

- Blocking Python versions in both files == stable classifiers in `pyproject.toml`; lowest ==
  `requires-python` lower bound == `mypy.ini` `python_version` == black `target_version`
  (checked by `check-matrix`).
- Codecov posts `codecov/project` and `codecov/patch` statuses on PRs (configured in
  `codecov.yml`); they are informational, and a drop needs a written reason in the PR
  (constitution II).
- Branch ruleset on `main` requires exactly one status check: `ci-success`.
