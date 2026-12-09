---

description: "Task list for the Release and CI Pipeline feature"
---

# Tasks: Release and CI Pipeline

**Input**: Design documents from `/specs/001-release-ci-pipeline/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md

**Tests**: Included. Constitution Principle II requires tests written first for new logic; this
applies to `scripts/release_tools.py`. Workflow YAML is validated by the quickstart scenarios
(V1–V13) rather than unit tests.

**Organization**: Tasks are grouped by user story (US1 CI, US2 release, US3 docs).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (US1, US2, US3)
- File paths are relative to the repository root

## Conventions for every task

- Pin every third-party GitHub Action by full commit SHA with a `# vX.Y.Z` comment
  (research R14). Set workflow-level `permissions: contents: read`; elevate per job only as the
  contracts specify.
- `scripts/release_tools.py` follows [contracts/release-tools-cli.md](./contracts/release-tools-cli.md):
  stdlib + `packaging` only, fully typed, exit codes 0/1/2, errors on stderr prefixed `error:`.
- Tests in `tests/tooling/` never touch the network; mock HTTP with `pytest-mock`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Align package metadata and tooling with Python ≥ 3.14 and add the release
toolchain (research R8, R16).

- [X] T001 Update `pyproject.toml`: `requires-python = ">=3.14"`; classifiers list only `Programming Language :: Python :: 3.14` and `3.15` (remove 3.16); `[tool.black] target_version = ['py314']`; add optional group `release = ["build", "twine", "pip-audit", "packaging"]` and add `release` to the `all` extra
- [X] T002 [P] Set `python_version = 3.14` in `mypy.ini` and add a `[mypy-scripts.*]` section so `scripts/` is type-checked with the same settings
- [X] T003 [P] In `setup.cfg` `[zest.releaser]`, add `tag-format = v{version}` and `release = no` (keep `create-wheel = yes`, `register = no`)
- [X] T004 [P] Create `.github/dependabot.yml` with weekly updates for the `github-actions` ecosystem (directory `/`) and the `pip` ecosystem (directory `/`)
- [X] T005 [P] Create the `scripts/` directory (no `__init__.py`; the tool runs as `python scripts/release_tools.py`) and an empty `tests/tooling/__init__.py`; tests import the script via `importlib.util.spec_from_file_location` in `tests/tooling/conftest.py`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The release-tools skeleton used by US1 (`check-matrix`) and US2 (all other commands).

**⚠️ CRITICAL**: Complete before US1 and US2 tool commands.

- [X] T006 Write failing tests in `tests/tooling/test_release_tools.py` for the CLI skeleton: unknown command exits 2; `--root` pointing at a temp dir with a minimal `pyproject.toml` is read; `load_project()` returns `version`, `requires_python` and the list of stable `Programming Language :: Python :: 3.X` classifiers
- [X] T007 Implement the skeleton in `scripts/release_tools.py`: `argparse` sub-commands registry, `--root` option, `load_project(root) -> ProjectInfo` (frozen dataclass using `tomllib`), `fail(msg) -> NoReturn` helper writing `error: …` to stderr and exiting 1, `write_outputs(**kv)` that appends to `$GITHUB_OUTPUT` when set and always prints `key=value`; make T006 pass

**Checkpoint**: `python scripts/release_tools.py --help` lists commands; `pytest tests/tooling -q` passes.

---

## Phase 3: User Story 1 - Every change is verified automatically (Priority: P1) 🎯 MVP

**Goal**: PRs and pushes to `main` run lint, full tests (with search services), docs and build
checks on GitHub Actions, aggregated into `ci-success`; Travis runs the test matrix as a second
opinion (spec FR-001–FR-007; [contracts/ci-checks.md](./contracts/ci-checks.md)).

**Independent Test**: quickstart scenarios V1–V5: a passing PR is green on both providers; a
version-specific failure, a mis-formatted changed file and matrix drift each fail only their own
check; a superseded run is cancelled.

### Tests for User Story 1

- [X] T008 [P] [US1] Write failing tests for `check-matrix` in `tests/tooling/test_release_tools.py`: passes when the blocking versions in a fixture `.github/workflows/ci.yml` (matrix entries without `experimental: true`) and `.travis.yml` (entries not under `jobs.allow_failures`, `-dev` suffix stripped) both equal the stable classifiers, and `requires-python` lower bound, `mypy.ini` `python_version` and `[tool.black] target_version` all equal the lowest; fails with a specific message for each mismatch (CI file, Travis file, requires-python, mypy, black)

### Implementation for User Story 1

- [X] T009 [US1] Implement `check-matrix` in `scripts/release_tools.py` (parse YAML with `yaml.safe_load` imported lazily — PyYAML is in the `test` extra; read `mypy.ini` with `configparser`; print `ok: 3.14, 3.15`) so T008 passes
- [X] T010 [US1] Create `.github/workflows/ci.yml` header: name `CI`; triggers `pull_request` (branches `main`), `push` (branches `main`), `workflow_call`; `permissions: contents: read`; concurrency group `ci-${{ github.workflow }}-${{ github.head_ref || github.run_id }}` with `cancel-in-progress: true` (FR-006); this workflow produces the `github` results of data-model.md CI Result.provider for the commit in data-model.md CI Result.commit (`github.sha`)
- [X] T011 [US1] Add job `lint-changed` to `.github/workflows/ci.yml` (Python 3.14, `fetch-depth: 0`, `pip install -e .[lint]`): compute changed `*.py` files with `git diff --name-only --diff-filter=ACMR` against `origin/${{ github.base_ref }}` on PRs or `${{ github.event.before }}` on pushes (when `before` is all zeros — new branch or force push — fall back to `HEAD~1`, and if that does not exist lint all files), excluding `src/fhirpath/core/antlr4_grammer/`; when the list is non-empty run `black --check`, `isort --check-only --diff`, `flake8`, `mypy --follow-imports=silent` on it; on `workflow_call` (release) lint all of `scripts/` only (research R10)
- [X] T012 [US1] Add job `lint-all` to `.github/workflows/ci.yml`: same tools over `src/fhirpath tests scripts`, `continue-on-error: ${{ vars.LINT_ALL_BLOCKING != 'true' }}` (FR-002)
- [X] T013 [US1] Add job `matrix-check` to `.github/workflows/ci.yml`: Python 3.14, `pip install packaging pyyaml`, run `python scripts/release_tools.py check-matrix` (FR-007; data-model.md CI Result.job value `matrix-check`)
- [X] T014 [P] [US1] Move the Elasticsearch and PostgreSQL image names and tags into one constant `SERVICE_IMAGES = {"elasticsearch": ("docker.elastic.co/elasticsearch/elasticsearch", "7.17.29"), "postgresql": ("postgres", "10.10")}` in `tests/_utils.py`, and make the `images.configure(...)` calls in `tests/fixtures.py` use it, so CI pre-pulls exactly the images the tests start
- [X] T015 [US1] Add job `test` to `.github/workflows/ci.yml` on `ubuntu-24.04` with matrix `include: [{python: "3.14"}, {python: "3.15"}, {python: "3.16", experimental: true}]`, `fail-fast: false`, `continue-on-error: ${{ matrix.experimental == true }}`, job name `test (${{ matrix.python }})`; `actions/setup-python` with `allow-prereleases: true` and pip cache; `pip install -e .[test]`; step "Pull search service images" that reads the image list with `python -c "from tests._utils import SERVICE_IMAGES; print(*(f'{i}:{t}' for i, t in SERVICE_IMAGES.values()))"`, `docker pull`s each, and on failure prints `Search service image <image> could not be pulled` and exits 1; `pytest --tb=native -v --cov=src/fhirpath --cov-report=xml tests` (FR-001; data-model.md CI Result.job)
- [X] T016 [US1] Add Codecov upload to the `test` job in `.github/workflows/ci.yml`: `codecov/codecov-action` with `token: ${{ secrets.CODECOV_TOKEN }}`, `files: coverage.xml`, only `if: github.event_name == 'push' && github.ref == 'refs/heads/main' && matrix.python == '3.14'` (FR-005)
- [X] T017 [P] [US1] Create `codecov.yml` at the repository root with `coverage.status.project.default` (`target: auto`, `threshold: 0.5%`, `informational: true`) and `coverage.status.patch.default` (`informational: true`), and `comment: {layout: "diff, files"}`, so coverage drops are visible on every PR (constitution II; contracts/ci-checks.md invariants)
- [X] T018 [US1] Add job `docs` to `.github/workflows/ci.yml`: Python 3.14, `pip install -e .[docs]`, `sphinx-build -W --keep-going -b html docs docs/_build/html` (FR-017)
- [X] T019 [US1] Add job `build` to `.github/workflows/ci.yml`: Python 3.14, `pip install build twine`, `python -m build`, `twine check --strict dist/*`
- [X] T020 [US1] Add job `ci-success` to `.github/workflows/ci.yml`: `needs: [lint-changed, lint-all, matrix-check, test, docs, build]`, `if: always()`; fail unless `lint-changed`, `matrix-check`, `docs`, `build` results are `success`, the `test` result is `success` (experimental entry already tolerated by `continue-on-error`), and `lint-all` is `success` when `vars.LINT_ALL_BLOCKING == 'true'` (FR-004; data-model.md CI Result.conclusion, CI Result.blocking)
- [X] T021 [P] [US1] Rewrite `.travis.yml` as test-only: `python: ["3.14", "3.15"]` (use `3.15-dev` if the jammy image lacks 3.15) plus a `jobs.include` entry `python: "3.16-dev"` listed under `jobs.allow_failures`; keep `services: docker`, `install: pip install -U pip && pip install -e .[test]`, `script: pytest --tb=native -v tests`; remove the Lint job and `after_success` coverage upload; keep `fast_finish: true` (FR-003; the `travis` results of data-model.md CI Result.provider)
- [X] T022 [P] [US1] Fix the existing warnings so `sphinx-build -W --keep-going -b html docs docs/_build/html` passes: regenerate API stubs with `sphinx-apidoc -o docs/ src/fhirpath` after deleting the stale `docs/fhirpath.*.rst` and `docs/modules.rst`, update `docs/index.rst` toctree, set `autodoc_mock_imports = ["elasticsearch"]` in `docs/conf.py` (plus any other optional backend imported at module level that is not in the `docs` extra), and fix remaining warnings in `docs/conf.py` / rst files; verify in a clean venv with only `pip install -e .[docs]` (research R12)
- [X] T023 [US1] Run the locally reproducible checks: `pytest tests/tooling -q`, `python scripts/release_tools.py check-matrix`, `sphinx-build -W --keep-going -b html docs docs/_build/html`, `python -m build && twine check --strict dist/*`; fix any failures in the files above

**Checkpoint**: After merging US1 and applying quickstart §1 step 3 (ruleset requiring `ci-success`), scenarios V1–V5 pass.

---

## Phase 4: User Story 2 - Release with staging step and approval gate (Priority: P1)

**Goal**: Pushing `v<version>` re-runs CI, verifies, builds once, publishes to Test PyPI,
smoke-tests, waits for approval, publishes identical files to PyPI and creates a GitHub release
(spec FR-008–FR-015; [contracts/release-workflow.md](./contracts/release-workflow.md)).

**Independent Test**: quickstart V8–V13: a mismatched tag aborts before upload; `v1.0.1rc1`
reaches Test PyPI and waits; approval publishes byte-identical files and a GitHub pre-release;
rejection leaves PyPI untouched; re-tagging a published version aborts; no PyPI credentials exist.

**Depends on**: Phase 2; `ci.yml` from US1 (called via `workflow_call`).

### Tests for User Story 2

- [X] T024 [P] [US2] Write failing tests for `check-tag` in `tests/tooling/test_release_tools.py`: `v1.2.0` ok with `version=1.2.0`, `prerelease=false`; `v1.2.0rc1` → `prerelease=true`; `1.2.0` fails (missing `v`, message suggests `v1.2.0`); `v1.2.0-RC1` fails (not normalized); `vfoo` fails; tag ≠ project version fails; outputs are appended to a temp `GITHUB_OUTPUT` file
- [X] T025 [P] [US2] Write failing tests for `check-unpublished` and `verify-digests` in `tests/tooling/test_release_tools.py` with mocked `urllib.request.urlopen`: 404 on both indexes → ok; 200 on either → fails naming the index; network error retried 3 times then fails; `verify-digests` passes when the JSON API `urls[].digests.sha256` equal every line in a temp `SHA256SUMS`, fails on a missing file or different digest
- [X] T026 [P] [US2] Write failing tests for `release-notes` and `check-lint-policy` in `tests/tooling/test_release_tools.py`: notes for `1.0.0` from a fixture HISTORY.rst return the section body only; `(unreleased)` heading fails; missing version fails; `check-lint-policy 1.1.0 --lint-all-blocking false` fails, `1.0.5 … false` ok, `1.1.0 … true` ok

### Implementation for User Story 2

- [X] T027 [US2] Implement `check-tag` in `scripts/release_tools.py` per data-model.md Version Tag.name, Version Tag.version, Version Tag.is_prerelease (use `packaging.version.Version`; normalized `str(Version(x))` must equal the tag without `v`); make T024 pass
- [X] T028 [US2] Implement `check-unpublished` (`--index testpypi|pypi|both`, URLs `https://test.pypi.org/pypi/fhirpath/<v>/json` and `https://pypi.org/pypi/fhirpath/<v>/json`, 3 retries) and `verify-digests` (`--sums`, `--index`) in `scripts/release_tools.py` per data-model.md Release Artifacts.SHA256SUMS; make T025 pass
- [X] T029 [US2] Implement `release-notes` (`--history`, match heading `<version> (<date>)` followed by a `---` underline, stop at the next version heading) and `check-lint-policy` in `scripts/release_tools.py`; make T026 pass
- [X] T030 [US2] Create `.github/workflows/release.yml` header: trigger `push: tags: ['v*']`; `permissions: contents: read`; concurrency group `release-${{ github.ref_name }}`, `cancel-in-progress: false`; job `ci` with `uses: ./.github/workflows/ci.yml` and `secrets: inherit` (FR-009)
- [X] T031 [US2] Add job `verify` to `.github/workflows/release.yml`: checkout with `fetch-depth: 0`, `pip install -e .[release]`; `check-tag ${{ github.ref_name }}` (expose `version`/`prerelease` as job outputs); `git fetch origin main` then `git merge-base --is-ancestor "$GITHUB_SHA" origin/main` failing with "tag is not on main"; `check-unpublished $version`; `check-lint-policy $version --lint-all-blocking ${{ vars.LINT_ALL_BLOCKING || 'false' }}`; `pip-audit` on runtime dependencies only, in a separate clean venv created with `python -m venv /tmp/audit && /tmp/audit/bin/pip install . pip-audit && /tmp/audit/bin/pip-audit --skip-editable` so release tooling is not audited (data-model.md Version Tag.commit)
- [X] T032 [US2] Add job `build` to `.github/workflows/release.yml` (`needs: [ci, verify]`): `python -m build`, `twine check --strict dist/*`, `cd dist && sha256sum *.whl *.tar.gz > SHA256SUMS`, append the sums to `$GITHUB_STEP_SUMMARY`, upload artifact `dist` with `if-no-files-found: error` (data-model.md Release Artifacts.sdist, Release Artifacts.wheel, Release Artifacts.workflow_artifact; FR-010)
- [X] T033 [US2] Add job `publish-testpypi` to `.github/workflows/release.yml` (`needs: build`, `environment: {name: testpypi, url: https://test.pypi.org/project/fhirpath/${{ needs.verify.outputs.version }}/}`, `permissions: id-token: write`): download `dist`, remove `dist/SHA256SUMS` from the upload set (move to a side dir), `pypa/gh-action-pypi-publish` with `repository-url: https://test.pypi.org/legacy/` (FR-011, FR-013)
- [X] T034 [US2] Add job `verify-testpypi` to `.github/workflows/release.yml` (`needs: publish-testpypi`): fresh venv on Python 3.14; retry up to 10×30 s `pip install --index-url https://test.pypi.org/simple/ --extra-index-url https://pypi.org/simple/ "fhirpath==$VERSION"`; `python -c "import fhirpath"`; assert `fhirpath --version` prints `v$VERSION`; then `release_tools.py verify-digests $VERSION --index testpypi` (FR-015)
- [X] T035 [US2] Add job `publish-pypi` to `.github/workflows/release.yml` (`needs: verify-testpypi`, `environment: {name: pypi, url: https://pypi.org/project/fhirpath/${{ needs.verify.outputs.version }}/}`, `permissions: id-token: write`): download the same `dist` artifact, exclude `SHA256SUMS`, `pypa/gh-action-pypi-publish` with `skip-existing: true` (FR-012; data-model.md Approval Record.environment)
- [X] T036 [US2] Add job `verify-pypi` to `.github/workflows/release.yml` (`needs: publish-pypi`): retry `release_tools.py verify-digests $VERSION --index pypi` up to 10×30 s (SC-004)
- [X] T037 [US2] Add job `github-release` to `.github/workflows/release.yml` (`needs: [verify, verify-pypi]`, `permissions: contents: write`): download `dist`, `release_tools.py release-notes $VERSION > notes.md`, `gh release create "${{ github.ref_name }}" dist/*.whl dist/*.tar.gz dist/SHA256SUMS --notes-file notes.md --verify-tag` plus `--prerelease` when `needs.verify.outputs.prerelease == 'true'`, `GH_TOKEN: ${{ github.token }}` (FR-014)
- [X] T038 [US2] Append a job summary in `publish-pypi` in `.github/workflows/release.yml` with tag, version, `SHA256SUMS` and a link to the run's deployment review history (`${{ github.server_url }}/${{ github.repository }}/actions/runs/${{ github.run_id }}`), where GitHub records the approving reviewer, decision and time (FR-012; data-model.md Approval Record.reviewer, Approval Record.decision, Approval Record.run_id, Approval Record.timestamp — run_id and timestamp are set by GitHub, the task only links them)
- [X] T039 [P] [US2] Replace the release targets in `Makefile`: delete `release`; change `dist` to `python -m build` followed by `twine check --strict dist/*`; keep `clean` (research R16; FR-020)

**Checkpoint**: After quickstart §1 (environments, trusted publishers), scenarios V8–V13 pass with `v1.0.1rc1`/`v1.0.1rc2`.

---

## Phase 5: User Story 3 - Documentation published to GitHub Pages (Priority: P2)

**Goal**: Every push to `main` publishes the Sphinx site to GitHub Pages; failed builds leave
the live site unchanged (spec FR-016–FR-018; [contracts/docs-workflow.md](./contracts/docs-workflow.md)).

**Independent Test**: quickstart V6–V7: a PR with a broken reference fails `docs`; a merged
docs edit appears on the site within 15 minutes.

**Depends on**: T022 (docs build clean with `-W`). The PR-time `docs` check is T018 in US1.

- [X] T040 [US3] Create `.github/workflows/docs.yml`: triggers `push: branches: [main]` and `workflow_dispatch`; `permissions: contents: read`; concurrency group `pages`, `cancel-in-progress: false`; job `build` (Python 3.14, `pip install -e .[docs]`, `sphinx-build -W --keep-going -b html docs docs/_build/html`, `actions/upload-pages-artifact` with `path: docs/_build/html`); job `deploy` (`needs: build`, `environment: {name: github-pages, url: ${{ steps.deployment.outputs.page_url }}}`, `permissions: pages: write, id-token: write`, `actions/deploy-pages` with `id: deployment`) (data-model.md Documentation Site.deployment, Documentation Site.url, Documentation Site.source_commit = `github.sha` of the run)
- [X] T041 [P] [US3] Set `html_baseurl = "https://nazrulworld.github.io/fhirpath/"` and update `copyright` to the current year range in `docs/conf.py` so canonical links point at the Pages site (data-model.md Documentation Site.url)
- [X] T042 [P] [US3] Delete `.readthedocs.yml` (FR-020) and update `[project.urls]` in `pyproject.toml`: add `Documentation = "https://nazrulworld.github.io/fhirpath/"`, replace `"Docs: RTD"`, set `"CI: GitHub" = "https://github.com/nazrulworld/fhirpath/actions"` and `"CI: Travis" = "https://app.travis-ci.com/github/nazrulworld/fhirpath"`
- [X] T043 [P] [US3] Update the docs and coverage badges/links in `README.rst` to point to GitHub Actions, Travis (travis-ci.com) and the GitHub Pages docs site instead of Read the Docs

**Checkpoint**: After quickstart §1 step 2 (Pages source = GitHub Actions), V6–V7 pass.

---

## Phase 6: Polish & Cross-Cutting Concerns

- [X] T044 [P] Delete `tox.ini` (stale py35–py38 config referencing a missing `requirements_dev.txt`; research R16)
- [X] T045 [P] Add a "Continuous integration" section to `CONTRIBUTING.rst`: what GitHub CI and Travis each run, the `ci-success` required check, the informational Codecov statuses and the rule that a coverage drop needs a written reason, changed-file vs full lint and the 1.1.0 deadline (`LINT_ALL_BLOCKING`), how to run the same checks locally (FR-019)
- [X] T046 [P] Add a "Releasing" section to `CONTRIBUTING.rst`: bump version + HISTORY entry via PR (zest.releaser `prerelease` or by hand), merge, `git tag v<version>` + push, check Test PyPI, approve in the `pypi` environment, who the approvers are, what to do on rejection/partial upload (bump to a new version; re-run `publish-pypi`), plus the one-time settings table from quickstart §1 (FR-019, SC-008)
- [X] T047 [P] Add an unreleased entry to `HISTORY.rst` describing: Python ≥ 3.14, GitHub Actions CI, Travis test-only, trusted-publishing release via Test PyPI with approval, docs on GitHub Pages, removal of Read the Docs config and `make release` (constitution IV)
- [X] T048 Run lint over the new code: `black --check scripts tests/tooling`, `isort --check-only scripts tests/tooling`, `flake8 scripts tests/tooling`, `mypy scripts/release_tools.py`; fix findings in `scripts/release_tools.py` and `tests/tooling/test_release_tools.py`
- [X] T049 Validate every workflow file with `actionlint` (if available) or a YAML parse of `.github/workflows/*.yml` and `.travis.yml`; confirm every `uses:` line is pinned to a 40-char SHA with a version comment and that no job has permissions beyond its contract (`.github/workflows/ci.yml`, `.github/workflows/release.yml`, `.github/workflows/docs.yml`)
- [ ] T050 Apply the one-time settings from `specs/001-release-ci-pipeline/quickstart.md` §1 (environments `testpypi`/`pypi` with reviewers, Pages source, `main` and `v*` rulesets, variable `LINT_ALL_BLOCKING=false`, secret `CODECOV_TOKEN`, trusted publishers on test.pypi.org and pypi.org, Travis auto-cancel) and tick each row in the PR description; this is the maintainer's step and gates the next task
- [ ] T051 Execute the quickstart validation scenarios V1–V13 from `specs/001-release-ci-pipeline/quickstart.md` after the settings task above is done, and record results in the PR description

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: none.
- **Foundational (Phase 2)**: after Setup (T001 for `packaging`/extras, T005 for dirs).
- **US1 (Phase 3)**: after Foundational.
- **US2 (Phase 4)**: after Foundational; its workflow (T030+) needs `ci.yml` from US1 (T010–T020).
  Its tool commands (T024–T029) can be built in parallel with US1.
- **US3 (Phase 5)**: needs T022 (clean docs build); otherwise independent of US1/US2.
- **Polish (Phase 6)**: after the stories it documents.

### Within each story

- Tests (T008, T024–T026) are written and fail before their implementation tasks.
- `ci.yml` jobs T010–T013, T015, T016, T018–T020 edit the same file: do them in order. T014 (`tests/_utils.py` images) must land before T015; T017 (`codecov.yml`) is independent.
- `release.yml` jobs T030–T038 edit the same file: do them in order.

### Story completion order

```text
Setup → Foundational → US1 (MVP) ─┬─→ US2 (release workflow)
                                  └─→ US3 (docs publish)   → Polish
            └─ US2 tool commands (T024–T029) in parallel with US1
```

## Parallel Example: after Foundational

```text
# Different files, no shared dependencies:
T008 [US1] check-matrix tests        (tests/tooling/test_release_tools.py)  ┐ same test file:
T024 [US2] check-tag tests                                                    ┘ coordinate or run sequentially
T021 [US1] Travis rewrite            (.travis.yml)
T022 [US1] docs warnings fix         (docs/)
T039 [US2] Makefile                  (Makefile)
T042 [US3] RTD removal + urls        (.readthedocs.yml, pyproject.toml — after T001)
T014 [US1] SERVICE_IMAGES constant   (tests/_utils.py, tests/fixtures.py)
T017 [US1] codecov.yml               (codecov.yml)
```

## Parallel Example: User Story 3

```text
T041 docs/conf.py base URL   T042 RTD removal/urls   T043 README badges
```

## Implementation Strategy

### MVP (User Story 1)

1. Phase 1 + Phase 2.
2. Phase 3 (US1): GitHub CI with `ci-success`, Travis test-only, clean docs build.
3. Validate with quickstart V1–V5, enable the `main` ruleset. Every later change is now gated.

### Incremental delivery

1. US2: release workflow; validate end to end with `v1.0.1rc1` (V8–V13), then cut the real release.
2. US3: GitHub Pages publishing (V6–V7); retire Read the Docs.
3. Polish: CONTRIBUTING, HISTORY, tox removal, final lint and workflow audit, apply one-time settings (T050), run V1–V13 (T051).
