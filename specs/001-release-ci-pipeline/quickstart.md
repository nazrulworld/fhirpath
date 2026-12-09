# Quickstart: Set up and validate the release and CI pipeline

Contracts referenced: [ci-checks](./contracts/ci-checks.md),
[release-workflow](./contracts/release-workflow.md), [docs-workflow](./contracts/docs-workflow.md),
[release-tools-cli](./contracts/release-tools-cli.md).

## 1. One-time settings (maintainer, done once)

GitHub repository `nazrulworld/fhirpath` → Settings:

1. **Environments**: create `testpypi` (deployment tags `v*`), `pypi` (required reviewers =
   maintainers, *Prevent self-review* off, deployment tags `v*`), `github-pages` (created by
   Pages).
2. **Pages**: Source = *GitHub Actions*.
3. **Rulesets**: `main` — require pull request, require status check `ci-success`, block force
   pushes. Tags `v*` — restrict creation/deletion to maintainers.
4. **Variables**: `LINT_ALL_BLOCKING=false`. **Secrets**: `CODECOV_TOKEN`.

Package indexes — add a *trusted publisher* (GitHub) on each:

| Index | Project | Owner | Repo | Workflow | Environment |
|---|---|---|---|---|---|
| test.pypi.org | fhirpath | nazrulworld | fhirpath | release.yml | testpypi |
| pypi.org | fhirpath | nazrulworld | fhirpath | release.yml | pypi |

Travis CI (travis-ci.com) → repository settings: enable *Auto cancel pull request builds*;
remove any old `PYPI_*` / codecov variables no longer used.

## 2. Local checks before pushing

```console
$ pip install -e .[test,lint,docs,release]
$ pytest tests/tooling -q                          # release tool unit tests pass
$ python scripts/release_tools.py check-matrix     # ok: 3.14, 3.15
$ python scripts/release_tools.py check-tag v1.0.0 # version=1.0.0 / prerelease=false
$ sphinx-build -W --keep-going -b html docs docs/_build/html   # no warnings
$ make dist                                        # sdist + wheel, twine check PASSED
```

## 3. Validation scenarios

| # | Scenario | Steps | Expected |
|---|---|---|---|
| V1 | PR passes (US1) | Open a PR with a trivial docs change | GitHub: all jobs green, `ci-success` green, `test (3.16)` may be yellow/red without blocking; Travis: 3.14/3.15 green. Total ≤ 30 min (SC-005) |
| V2 | Failing test is pinpointed (US1-2) | PR adding `assert sys.version_info < (3, 15)` in a test | Only `test (3.15)` (and 3.16) fail; `ci-success` fails; merge blocked |
| V3 | Lint on changed file blocks (US1-3) | PR with a mis-formatted new `.py` file | `lint-changed` fails, tests pass; `lint-all` result shown but not blocking |
| V4 | Superseded run cancelled (FR-006) | Push two commits to a PR quickly | First run shows *cancelled* |
| V5 | Matrix drift detected (FR-007) | PR removing `3.15` from `.travis.yml` | `matrix-check` fails |
| V6 | Docs break caught (US3-2) | PR with a broken `:ref:` | `docs` check fails; live site unchanged |
| V7 | Docs publish (US3-1) | Merge a docs edit | `docs.yml` deploys; change visible ≤ 15 min (SC-006) |
| V8 | Bad tag rejected (US2-5) | Push tag `v9.9.9` (≠ project version) | `verify` fails; nothing on Test PyPI/PyPI |
| V9 | Full release dry run (US2) | Bump to `1.0.1rc1` + HISTORY entry via PR; merge; tag `v1.0.1rc1`; push tag | Test PyPI shows 1.0.1rc1; `verify-testpypi` green; run waits at `publish-pypi`; PyPI unchanged while waiting |
| V10 | Approval publishes identical files (US2-3) | Approve the V9 run | PyPI 1.0.1rc1 published; `verify-pypi` ok; GitHub pre-release `v1.0.1rc1` with notes and files; run records approver (SC-002, SC-004) |
| V11 | Rejection leaves PyPI untouched (US2-4) | Tag `v1.0.1rc2`, reject at approval | Test PyPI has rc2, PyPI does not; no GitHub release |
| V12 | Re-release of existing version blocked | Delete and re-push tag `v1.0.1rc1` | `verify` fails: already published |
| V13 | No stored credentials (SC-003) | Inspect repo secrets/variables and workflows | No PyPI tokens anywhere; only `CODECOV_TOKEN` secret |

After V9–V11, the first real release is `v1.0.0` (or the next unreleased version) following
the procedure in `CONTRIBUTING.rst` (SC-008: a new maintainer can do it from that document).
