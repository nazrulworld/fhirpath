# Implementation Plan: Release and CI Pipeline

**Branch**: `001-release-ci-pipeline` | **Date**: 2026-12-09 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-release-ci-pipeline/spec.md`

## Summary

Add GitHub Actions as the primary CI (static checks, full test matrix with the Docker-backed
search tests, docs build, package build, aggregated into one required `ci-success` check),
slim Travis CI down to an independent test-matrix second opinion, and add two delivery
workflows: a tag-triggered release (`v*`) that re-runs CI, builds once, publishes to Test PyPI
via trusted publishing, smoke-tests the install, waits for maintainer approval in a protected
`pypi` environment, publishes the identical files to PyPI and creates a GitHub release; and a
docs workflow that publishes the Sphinx site to GitHub Pages on every push to `main`. Release
gating logic lives in a small, typed, tested script. Stale release/docs paths (Makefile upload,
Read the Docs, tox) are removed and package metadata is aligned on Python ≥ 3.14.
Decisions and alternatives: [research.md](./research.md).

## Technical Context

**Language/Version**: Python 3.14 (minimum) and 3.15 supported; 3.16 pre-release tracked
non-blocking. Workflow definitions in YAML.

**Primary Dependencies**: GitHub Actions (`actions/checkout`, `actions/setup-python`,
`actions/upload-artifact`/`download-artifact`, `actions/upload-pages-artifact`,
`actions/deploy-pages`, `pypa/gh-action-pypi-publish`, `codecov/codecov-action`), Travis CI;
Python tooling `build`, `twine`, `pip-audit`, `packaging`; existing pytest,
pytest-docker-fixtures, black, isort, flake8 + bugbear, mypy, Sphinx + sphinx-rtd-theme.

**Storage**: N/A (workflow artifacts and package indexes only).

**Testing**: pytest. New unit tests for `scripts/release_tools.py` in `tests/tooling/`;
end-to-end validation through the scenarios in [quickstart.md](./quickstart.md) (PR checks,
pre-release tag `v1.0.1rc1` through Test PyPI and approval).

**Target Platform**: GitHub-hosted `ubuntu-24.04` runners; Travis CI `jammy`; GitHub Pages;
Test PyPI and PyPI.

**Project Type**: Python library + CLI (repository infrastructure feature).

**Performance Goals**: PR feedback ≤ 30 min (SC-005); docs live ≤ 15 min after merge (SC-006).

**Constraints**: No long-lived publishing credentials (FR-013); least-privilege workflow
permissions and SHA-pinned actions (constitution VI); identical files on both indexes (FR-010);
Travis outage never blocks merge/release (FR-004).

**Scale/Scope**: 3 GitHub workflows, 1 Travis config, 1 tooling script (+ tests), metadata and
docs updates; ~2 test-matrix entries per CI provider plus one pre-release entry.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle / Gate | Assessment | Status |
|---|---|---|
| I. Specification Conformance | No engine/search behaviour change. CI keeps the conformance suite in the required test run. | Pass |
| II. Test-First | Release gating logic is a Python module with unit tests written first (`tests/tooling/`); workflows validated by quickstart scenarios. Integration tests keep using shared fixtures. | Pass |
| III. Typed, idiomatic Python | `scripts/release_tools.py` fully typed, passes black/isort/flake8/mypy; changed-file lint becomes blocking; ANTLR output stays excluded. | Pass |
| IV. Stable API & SemVer | No public API change. `v`-prefixed SemVer/PEP 440 tags enforced; HISTORY.rst entry required and used for release notes. Dropping Python < 3.14 is already in the unreleased 1.0.0 (MAJOR) — no extra bump. | Pass |
| V. Simplicity & minimal deps | No new runtime dependencies; tooling deps only in a new `release` extra. Reuses pytest-docker-fixtures, zest.releaser. One script instead of several actions. | Pass |
| VI. Security & supply chain | Trusted publishing, approval gate, `contents: read` default, per-job elevation, SHA-pinned actions + Dependabot, `pip-audit` before release, no `eval`/string queries introduced. Only secret: `CODECOV_TOKEN` (non-publishing). | Pass |
| VII. Documentation | CONTRIBUTING gains release/CI sections (FR-019); docs build blocks merge with `-W`; stale API stubs regenerated. | Pass |
| Gate 1 (PR-only `main`) | Enforced via branch ruleset (R17). | Pass |
| Gate 2 (required checks) | `ci-success` aggregates tests, lint, docs, build. Legacy-file lint exception time-boxed to 1.1.0 and enforced by `check-lint-policy`. | Pass (sanctioned exception) |
| Gate 5 (release path) | Exactly the release workflow defined here. | Pass |
| Technology constraints | Metadata/mypy/black/CI matrices aligned to `requires-python >= 3.14`, verified by `check-matrix`. | Pass |

**Post-design re-check (after Phase 1)**: unchanged — all Pass. Contracts introduce no
secret-bearing inputs; the data model adds no runtime code paths.

## Project Structure

### Documentation (this feature)

```text
specs/001-release-ci-pipeline/
├── plan.md              # This file
├── research.md          # Phase 0: decisions R1–R17
├── data-model.md        # Phase 1: entities and release state machine
├── quickstart.md        # Phase 1: one-time setup + validation scenarios
├── contracts/
│   ├── ci-checks.md         # Triggers, jobs, check names, blocking rules
│   ├── release-workflow.md  # Release triggers, jobs, gates, environments, outputs
│   ├── docs-workflow.md     # Docs publishing contract
│   └── release-tools-cli.md # scripts/release_tools.py command contract
├── checklists/
│   └── requirements.md
└── tasks.md             # Phase 2 (/speckit-tasks — not created here)
```

### Source Code (repository root)

```text
.github/
├── workflows/
│   ├── ci.yml            # NEW: lint, tests (3.14, 3.15, 3.16-pre), docs, build, ci-success; workflow_call
│   ├── release.yml       # NEW: v* tags → ci → verify → build → testpypi → verify-testpypi → pypi → github-release
│   └── docs.yml          # NEW: push to main → build → deploy to GitHub Pages
└── dependabot.yml        # NEW: github-actions + pip, weekly

codecov.yml               # NEW: informational project/patch coverage statuses
.travis.yml               # CHANGED: test matrix only (3.14, 3.15, 3.16-dev allowed failure); no lint, no coverage
scripts/
└── release_tools.py      # NEW: check-tag, check-unpublished, check-matrix, release-notes, check-lint-policy
tests/
└── tooling/
    ├── __init__.py
    ├── conftest.py             # NEW: loads scripts/release_tools.py as a module
    └── test_release_tools.py  # NEW: unit tests (no network; HTTP mocked)
    (tests/_utils.py, tests/fixtures.py CHANGED: service image names in one SERVICE_IMAGES constant)

pyproject.toml            # CHANGED: requires-python >=3.14, classifiers, black target, urls, `release` extra
mypy.ini                  # CHANGED: python_version = 3.14; include scripts/
setup.cfg                 # CHANGED: [zest.releaser] tag-format = v{version}, release = no
Makefile                  # CHANGED: drop `release`; `dist` uses python -m build + twine check
CONTRIBUTING.rst          # CHANGED: CI layout, release procedure, approvers, settings
docs/                     # CHANGED: regenerated API stubs; conf.py fixes so `-W` passes
HISTORY.rst               # CHANGED: unreleased entry
.readthedocs.yml          # REMOVED
tox.ini                   # REMOVED
```

**Structure Decision**: Single-project repository; this feature adds infrastructure files under
`.github/`, a tooling script under `scripts/` (already excluded from the sdist by
`MANIFEST.in`'s `prune scripts`) with tests under `tests/tooling/`, and edits configuration at
the root. No changes under `src/fhirpath`.

## Complexity Tracking

No constitution violations requiring justification. The one sanctioned exception (full-code-base
lint non-blocking until 1.1.0) is defined by Quality Gate 2 and the spec clarification, and is
mechanically enforced by `release_tools.py check-lint-policy`.
