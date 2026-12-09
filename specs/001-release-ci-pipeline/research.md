# Research: Release and CI Pipeline

**Feature**: [spec.md](./spec.md) | **Plan**: [plan.md](./plan.md) | **Date**: 2026-12-09

Each section records one decision: what was chosen, why, and what else was considered.
Repository facts that drove the decisions are listed first.

## Repository facts (as of 2026-12-09)

- Only `.travis.yml` exists for CI; `.github/` holds just `ISSUE_TEMPLATE.md`.
- `.travis.yml` tests 3.10–3.14, runs lint as an allowed failure, uploads coverage to Codecov.
- `pyproject.toml`: version `1.0.0`, `requires-python = ">=3.11"`, classifiers 3.14/3.15/3.16,
  black `target_version = ['py310']`; `mypy.ini` `python_version = 3.10`; `tox.ini` lists
  py35–py38 and references a non-existent `requirements_dev.txt`.
- Existing git tags are bare (`0.9.1`); `1.0.0` is not tagged yet. `setup.cfg` configures
  zest.releaser (`create-wheel = yes`, `register = no`).
- `Makefile` `release` target uploads with `twine` from a laptop; `dist` uses `setup.py`.
- `.readthedocs.yml` targets Python 3.7; the Homepage URL is `https://nazrul.me/fhirpath/`.
- `docs/` is Sphinx (`sphinx_rtd_theme`); committed API stubs (`fhirpath.connectors.rst`,
  `fhirpath.dialects.rst`, `fhirpath.engine.rst`, …) name modules that moved under
  `fhirpath.search` / `fhirpath.core`, so autodoc emits warnings today. `docs/conf.py` imports
  `fhirpath`, so the package must be installed for the docs build.
- `tests/fixtures.py` starts Elasticsearch 7.17 and PostgreSQL 10 containers via
  pytest-docker-fixtures. With `TRAVIS` set, the Postgres fixtures assume a local service (and
  the Postgres-backed tests are skipped on Travis); Elasticsearch always uses Docker.

## R1. CI platform layout on GitHub

- **Decision**: GitHub Actions with three workflows: `ci.yml` (pull requests, pushes to `main`,
  and `workflow_call`), `release.yml` (push of tags `v*`), `docs.yml` (push to `main`). `ci.yml`
  ends in an aggregate job `ci-success` that is the single required status check.
- **Rationale**: One reusable CI definition is used both as the PR gate and inside the release
  (FR-009 "CI passed for that commit") without duplicating jobs. A single aggregate check keeps
  branch protection stable when matrix entries change.
- **Alternatives**: one monolithic workflow with `if:` per trigger (harder to read and to grant
  least-privilege permissions per job); requiring every matrix job in branch protection (breaks
  each time the matrix changes).

## R2. Proving "CI passed" before a release

- **Decision**: `release.yml` calls `ci.yml` via `workflow_call` on the tagged commit and makes
  all publish jobs depend on it.
- **Rationale**: The tagged commit is re-verified in the same run, so the gate cannot be skipped
  and needs no GitHub API queries or tokens. Cost is one extra CI run per release.
- **Alternatives**: query the Checks API for the commit's `ci-success` status (racy if the tag
  is pushed before CI finishes; needs extra permission and parsing); trust branch protection
  alone (does not cover a tag pushed on an unmerged commit).

## R3. Publishing to Test PyPI and PyPI

- **Decision**: PyPI *trusted publishing* (OIDC) using `pypa/gh-action-pypi-publish`, from two
  jobs bound to GitHub environments `testpypi` and `pypi`. Each index registers
  `nazrulworld/fhirpath`, workflow `release.yml`, and the matching environment as a trusted
  publisher. Only those jobs get `id-token: write`.
- **Rationale**: Meets FR-013 / SC-003 and constitution VI (no stored tokens). The
  environment name is part of the trust, so a different workflow or job cannot publish.
- **Alternatives**: API tokens in repository secrets (long-lived credential, rejected by
  constitution VI); `twine upload` with tokens from the Makefile (current state, rejected).

## R4. Manual approval gate

- **Decision**: The `pypi` environment has *Required reviewers* = repository maintainers,
  *Prevent self-review* **off** (clarification: tagger may approve), and a deployment rule
  restricting it to tags matching `v*`. GitHub records approver and time on the run (FR-012).
  Pending approvals expire after GitHub's fixed 30-day limit; an expired or rejected run leaves
  PyPI untouched (spec US2 scenario 4).
- **Rationale**: Built-in, auditable, no extra tooling; second-reviewer rule can be enabled
  later in settings only.
- **Alternatives**: a `workflow_dispatch` "promote" workflow (approval not tied to the original
  build artifacts; easy to promote the wrong version); an issue-comment bot (extra moving parts).

## R5. Build once, publish identical files

- **Decision**: A `build` job runs `python -m build` (sdist + wheel) and `twine check --strict`,
  writes `SHA256SUMS`, and uploads `dist/` as a workflow artifact. Test PyPI, PyPI and the
  GitHub release jobs only download that artifact. After the PyPI upload, a job compares the
  SHA-256 digests reported by the PyPI JSON API for the version with `SHA256SUMS` (SC-004).
- **Rationale**: FR-010 requires a single build; artifacts in the same run are immutable.
- **Alternatives**: rebuild per index (non-identical files; violates FR-010).

## R6. Release pre-flight checks (tag, version, branch, index state)

- **Decision**: A small, typed, unit-tested Python module `scripts/release_tools.py`
  (stdlib + `packaging`) with sub-commands used by the workflows:
  - `check-tag` — tag matches `^v<PEP 440 version>$` and equals `project.version` after
    stripping `v`; flags pre-releases.
  - `check-unpublished` — version absent on Test PyPI and PyPI (JSON API; 404 = absent).
  - `check-matrix` — blocking Python versions in `.github/workflows/ci.yml` and `.travis.yml`
    equal the stable `Programming Language :: Python :: 3.X` classifiers, and
    `requires-python` lower bound, `mypy.ini` `python_version` and black `target_version` all
    equal the lowest of them (FR-007).
  - `release-notes` — prints the `HISTORY.rst` section for a version (FR-014).
  - `check-lint-policy` — fails when the version is ≥ 1.1.0 and the full-codebase lint job is
    still marked non-blocking (enforces the clarified deadline).
  - `verify-digests` — compares an index's SHA-256 digests for the version with `SHA256SUMS`
    (R5).
  "Tag commit on `main`" is checked in the workflow with
  `git merge-base --is-ancestor "$GITHUB_SHA" origin/main` after fetching `main`.
- **Rationale**: Constitution II/III: logic that gates releases is tested and typed rather than
  buried in YAML shell. Same script runs locally (quickstart).
- **Alternatives**: inline Bash/`jq` in YAML (untestable); third-party "version check" actions
  (supply-chain surface, constitution VI).

## R7. Test PyPI smoke test before approval

- **Decision**: After the Test PyPI upload, a `verify-testpypi` job on Python 3.14 downloads
  only `fhirpath==<version>` from Test PyPI (`pip download --no-deps --index-url
  https://test.pypi.org/simple/`, retrying up to 10 × 30 s for index propagation), installs
  that wheel with its dependencies resolved from PyPI, then runs `python -c "import
  fhirpath"` and checks that `fhirpath --version` prints `v<version>`. It also runs
  `verify-digests --index testpypi`. The `pypi` job depends on it (FR-015).
- **Rationale**: Proves the uploaded files install and import, and that the declared
  dependencies resolve, before a human is asked. Downloading only our package from Test PyPI
  rules out dependency confusion (a look-alike dependency on Test PyPI is never installed).
- **Alternatives**: `--extra-index-url` mixing both indexes (dependency-confusion risk);
  install from the local wheel (doesn't test the index); skip the smoke test (rejected by
  FR-015).

## R8. Python version matrix

- **Decision**: GitHub CI tests 3.14 and 3.15 (blocking) and 3.16 via
  `actions/setup-python` with `allow-prereleases: true` and `continue-on-error: true`.
  Travis tests 3.14 and 3.15, plus `3.16-dev` under `allow_failures`. Metadata becomes
  `requires-python = ">=3.14"`, classifiers 3.14 and 3.15 (3.16 classifier removed until 3.16
  is final), black `target_version = ['py314']`, mypy `python_version = 3.14`.
- **Rationale**: Clarification Q1. `check-matrix` (R6) keeps the three in sync.
- **Risk**: Travis' jammy images may lag on 3.15; fallback is `3.15-dev` there, which still
  counts as the 3.15 entry for `check-matrix`. Some test dependencies (lxml, psycopg2-binary)
  may lack 3.16 wheels; acceptable because 3.16 is non-blocking.

## R9. Search integration tests on both CIs

- **Decision**: Keep pytest-docker-fixtures. GitHub-hosted `ubuntu-24.04` runners have Docker,
  so the fixtures start ES and PG containers unchanged. Travis keeps `services: docker`. A
  pre-test step pulls both images and fails with a clear "service image unavailable" message
  (spec edge case). All supported versions run the full suite (no split).
- **Rationale**: No test code changes; both providers already support Docker.
- **Alternatives**: GitHub `services:` containers with `ELASTICSEARCH`/`POSTGRESQL` env vars
  (faster startup, but diverges from local runs and Travis; can be adopted later if SC-005
  is at risk).

## R10. Static checks: changed files block, full code base reports

- **Decision**: `ci.yml` job `lint` has two steps sets:
  1. *changed-files* (blocking): compute `git diff --name-only --diff-filter=ACMR
     <base>...HEAD -- '*.py'` excluding `src/fhirpath/core/antlr4_grammer/`; run black
     `--check`, isort `--check-only`, flake8 and `mypy --follow-imports=silent` on that list.
     On pushes to `main`, the base is the previous commit.
  2. *full code base* (non-blocking until 1.1.0): same tools over `src/fhirpath tests`, with
     `continue-on-error: ${{ vars.LINT_ALL_BLOCKING != 'true' }}`.
  Travis drops its Lint job (GitHub runs all static checks — clarification of FR-003).
- **Rationale**: Clarification Q2; the repository variable flip is the single switch, and
  `check-lint-policy` (R6) makes forgetting it fail the 1.1.0 release.
- **Alternatives**: pre-commit.ci (another external service); baseline files for flake8/mypy
  (more tooling to maintain).

## R11. Coverage reporting

- **Decision**: Coverage is uploaded only from GitHub CI, on pushes to `main`, from the 3.14
  job, using `codecov/codecov-action` with `CODECOV_TOKEN` (repository secret — the only
  secret; it grants upload to Codecov, not publishing). Travis stops uploading.
- **Rationale**: FR-005; Travis is test-only by clarification; avoids double uploads.
- **Coverage drop visibility** (constitution II): a `codecov.yml` enables `codecov/project`
  (threshold 0.5 %) and `codecov/patch` statuses on PRs as informational checks, so a drop is
  visible and must be explained in the PR; they are not part of `ci-success`.

## R12. Documentation build and GitHub Pages

- **Decision**: `ci.yml` job `docs` builds with `sphinx-build -W --keep-going -b html docs
  docs/_build/html` after `pip install -e .[docs]` (FR-017). `docs.yml` on push to `main` (and
  `workflow_dispatch`) builds the same way, uploads with `actions/upload-pages-artifact`, and a
  separate `deploy` job using `actions/deploy-pages` publishes to the `github-pages`
  environment. Pages source is set to *GitHub Actions*. Concurrency group `pages` with
  `cancel-in-progress: false`. A failed build never reaches `deploy`, so the live site stays
  (FR-018). Stale API stubs are regenerated with `sphinx-apidoc` and committed so `-W` passes.
  `docs/conf.py` sets `autodoc_mock_imports` for optional backends imported at module level
  (`elasticsearch` in `fhirpath.search.connectors.factory.es`), because the docs jobs install
  only `.[docs]`; otherwise autodoc import failures become `-W` errors.
- **Site URL**: `https://nazrulworld.github.io/fhirpath/`; if the account's user site has the
  custom domain `nazrul.me`, GitHub serves it at `https://nazrul.me/fhirpath/`, matching the
  current Homepage URL. `project.urls` gains a `Documentation` entry; the RTD entry is removed.
- **Alternatives**: push built HTML to a `gh-pages` branch (extra branch, write token needed);
  keep Read the Docs (rejected by spec: one place to host docs).

## R13. GitHub release creation

- **Decision**: After the PyPI upload and digest check, a `github-release` job runs
  `gh release create "v$VERSION" dist/* --notes-file notes.md --verify-tag` (plus
  `--prerelease` for pre-release versions), with notes from `release-notes` (R6). Job has
  `contents: write` only.
- **Rationale**: `gh` is preinstalled on runners; no third-party action (constitution VI).

## R14. Supply chain and permissions

- **Decision**: Every workflow sets top-level `permissions: contents: read`; jobs elevate only
  what they need (`id-token: write` for publish jobs, `pages: write` + `id-token: write` for
  deploy, `contents: write` for the GitHub release). All third-party actions are pinned by full
  commit SHA with a version comment. `.github/dependabot.yml` updates `github-actions` and
  `pip` weekly. The release `verify` job runs `pip-audit` against the installed runtime
  dependencies and fails on known vulnerabilities (constitution VI).
- **Alternatives**: tag-pinned actions (mutable), no audit (violates constitution VI).

## R15. Concurrency and cancelling superseded runs

- **Decision**: `ci.yml` uses `concurrency: {group: ci-${{ github.workflow }}-${{
  github.head_ref || github.run_id }}, cancel-in-progress: true}` — PR runs cancel older runs
  of the same PR; pushes to `main` and release calls are never cancelled. `release.yml` uses a
  per-tag group without cancellation. Travis: enable *Auto cancel pull request builds* in the
  repository settings (documented).

## R16. Retiring old paths and aligning local tooling

- **Decision**: Remove `.readthedocs.yml` and `tox.ini` (stale, unused). In the `Makefile`,
  delete `release`, change `dist` to `python -m build && twine check --strict dist/*`.
  Keep zest.releaser for local version bump/changelog/tag but set
  `tag-format = v{version}` and `release = no` in `[zest.releaser]` so it never uploads and
  produces `v`-prefixed tags. Add an optional dependency group `release = ["build", "twine",
  "pip-audit", "packaging"]` used by CI and maintainers. Update `[project.urls]` (CI:
  GitHub Actions, CI: Travis → travis-ci.com, Documentation → Pages).
- **Rationale**: FR-020: one documented way to release, one place for docs.

## R17. Repository protection settings (manual, documented)

- **Decision**: Documented in CONTRIBUTING (FR-019) and the quickstart: branch ruleset on
  `main` requiring PRs and the `ci-success` check (Travis not required — FR-004); tag ruleset
  on `v*` so only maintainers can create/delete release tags; environments `testpypi`, `pypi`
  (reviewers), `github-pages`; trusted publishers on both indexes; repository variable
  `LINT_ALL_BLOCKING=false`; secret `CODECOV_TOKEN`; Pages source = GitHub Actions.
- **Rationale**: These live in GitHub/PyPI settings, not in files; they are verified by the
  quickstart checks.
