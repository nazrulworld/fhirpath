# Contract: Release workflow — `.github/workflows/release.yml`

**Trigger**: `push` of tags matching `v*`. No other trigger can publish (FR-008). Tags that
match `v*` but fail `check-tag` abort in `verify`.

**Workflow permissions**: `contents: read`. **Concurrency**: group `release-<tag>`, no
cancellation.

## Jobs (in dependency order)

| Job | Needs | Environment | Extra permissions | Does | Fails when |
|---|---|---|---|---|---|
| `ci` | — | — | — | `uses: ./.github/workflows/ci.yml` on the tagged commit | `ci-success` fails (FR-009) |
| `verify` | — | — | — | `check-tag`; tag commit ancestor of `origin/main`; `check-unpublished`; `release-notes` (notes exist before anything is uploaded); `check-lint-policy`; `pip-audit` on runtime deps | any check fails (FR-009, constitution VI) |
| `build` | `ci`, `verify` | — | — | `python -m build`; `twine check --strict`; write `SHA256SUMS`; upload artifact `dist` | build/metadata invalid (FR-010) |
| `publish-testpypi` | `build` | `testpypi` | `id-token: write` | download `dist`; `pypa/gh-action-pypi-publish` with `repository-url: https://test.pypi.org/legacy/` | upload error (FR-011) |
| `verify-testpypi` | `publish-testpypi` | — | — | download only `fhirpath==<version>` from Test PyPI (retry 10×30 s), install it with dependencies from PyPI, `import fhirpath`, `fhirpath --version` prints `v<version>`, `verify-digests --index testpypi` | not installable/importable (FR-015) |
| `publish-pypi` | `verify-testpypi` | `pypi` (**required reviewers**) | `id-token: write` | waits for approval; download same `dist`; publish with `skip-existing: true` | rejected/expired → never runs (FR-012) |
| `verify-pypi` | `publish-pypi` | — | — | `release_tools.py verify-digests <version> --index pypi` | mismatch (SC-004) |
| `github-release` | `verify-pypi` | — | `contents: write` | `release-notes` → `gh release create v<version> dist/* --verify-tag [--prerelease]` | — (FR-014) |

`skip-existing: true` is only on `publish-pypi`, so re-running that job after a partial upload
uploads only the missing files; the "version already exists" case is caught earlier by
`check-unpublished` in `verify`.

## Environments (repository settings)

| Name | Protection | Deployment rule |
|---|---|---|
| `testpypi` | none | tags `v*` |
| `pypi` | Required reviewers: maintainers; prevent self-review **off**; 30-day wait limit (GitHub default) | tags `v*` |

## Trusted publishers (index settings)

| Index | Owner/repo | Workflow | Environment |
|---|---|---|---|
| test.pypi.org | `nazrulworld/fhirpath` | `release.yml` | `testpypi` |
| pypi.org | `nazrulworld/fhirpath` | `release.yml` | `pypi` |

## Outputs

- Test PyPI and PyPI releases `fhirpath==<version>` with identical files.
- GitHub release `v<version>` with `dist/*` attached, body = HISTORY.rst section, marked
  pre-release when applicable.
- Run summary lists tag, version, `SHA256SUMS`, approver.
