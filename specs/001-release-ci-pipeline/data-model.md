# Data Model: Release and CI Pipeline

There is no persistent application data. The "entities" are the objects the pipeline creates,
checks and moves between states. Each lists its fields, where it lives, and validation rules
traced to the spec.

## Version Tag

| Field | Type | Source |
|---|---|---|
| `name` | string, e.g. `v1.2.0`, `v1.2.0rc1` | git tag pushed by a maintainer |
| `version` | PEP 440 version = `name` without leading `v` | derived |
| `is_prerelease` | bool (`a`, `b`, `rc`, `.dev` segments) | derived via `packaging.version` |
| `commit` | SHA | tag target |

**Validation** (FR-008, FR-009): matches `^v` + valid PEP 440 public version, normalized form
equal to the tag text; `version == project.version` in `pyproject.toml`; `commit` reachable
from `origin/main`; version absent from Test PyPI and PyPI. Other tags do not trigger a release.

## Release Artifacts

| Field | Type | Notes |
|---|---|---|
| `sdist` | `fhirpath-<version>.tar.gz` | built once (FR-010) |
| `wheel` | `fhirpath-<version>-py3-none-any.whl` | built once |
| `SHA256SUMS` | text, `<digest>  <filename>` per line | produced by `build` job |
| `workflow_artifact` | GitHub Actions artifact `dist` | the only source for every upload |

**Validation**: `twine check --strict` passes; PyPI JSON API digests for the version equal
`SHA256SUMS` (SC-004).

## CI Result

| Field | Type | Notes |
|---|---|---|
| `provider` | `github` \| `travis` | |
| `commit` | SHA | |
| `job` | `lint-changed`, `lint-all`, `matrix-check`, `test (3.14)`, `test (3.15)`, `test (3.16)`, `docs`, `build`, `ci-success` | see [contracts/ci-checks.md](./contracts/ci-checks.md) |
| `conclusion` | `success` \| `failure` \| `cancelled` \| `skipped` | |
| `blocking` | bool | per contract table |

**Rule**: `ci-success` = success iff every blocking GitHub job succeeded. Travis results are
informational for merge and release (FR-004).

## Approval Record

| Field | Type | Notes |
|---|---|---|
| `environment` | `pypi` | protected environment |
| `run_id` | GitHub run id of `release.yml` | set by GitHub; surfaced in the run summary link |
| `reviewer` | GitHub login | must be a configured approver; may equal the tagger |
| `decision` | `approved` \| `rejected` \| `expired` (30 days) | |
| `timestamp` | ISO-8601 | set by GitHub on the deployment review (FR-012); not written by the pipeline |

## Approvers

Set of GitHub logins configured as required reviewers on the `pypi` environment = repository
maintainers. Self-approval allowed (clarification Q3).

## Documentation Site

| Field | Type | Notes |
|---|---|---|
| `source_commit` | SHA on `main` | the `github.sha` of the `docs.yml` run that built the deployment |
| `url` | `https://nazrulworld.github.io/fhirpath/` (served as `https://nazrul.me/fhirpath/` if the user site has that custom domain) | |
| `deployment` | `github-pages` environment deployment | replaced only by a successful build (FR-018) |

## Release state machine

```text
                      tag v* pushed
                           │
                           ▼
                    ┌─────────────┐  CI fails / tag check fails / not on main /
                    │  Verifying  │──version already published / audit fails──▶ Aborted
                    └─────┬───────┘                                            (nothing uploaded)
                          │ ok
                          ▼
                    ┌─────────────┐  build or twine check fails
                    │  Building   │──────────────────────────────────────────▶ Aborted
                    └─────┬───────┘
                          ▼
                    ┌─────────────┐  upload fails
                    │ Staged      │──────────────────────────────────────────▶ Failed-staging
                    │ (Test PyPI) │                                            (re-run job)
                    └─────┬───────┘
                          ▼ install + import ok
                    ┌─────────────┐  smoke test fails
                    │ Awaiting    │◀─────────────────────────────────────────  (no approval offered;
                    │ approval    │                                            run ends Failed)
                    └─────┬───────┘
          rejected/expired│        approved
          ┌───────────────┘           │
          ▼                           ▼
       Rejected               ┌─────────────┐ partial upload
   (PyPI untouched)           │ Publishing  │─────────────▶ Failed-publish ──re-run job──┐
                              └─────┬───────┘          (skip-existing uploads the rest) │
                                    ▼ digests match ◀───────────────────────────────────┘
                              ┌─────────────┐
                              │ Released    │ → GitHub release created
                              └─────────────┘
```

A rejected, expired, or aborted version number cannot be reused on an index once uploaded to
it; the maintainer bumps the version (for example `v1.2.0rc2`) and tags again.
