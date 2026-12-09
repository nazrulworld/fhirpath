# Contract: `scripts/release_tools.py`

Command-line tool used by the workflows and runnable locally:
`python scripts/release_tools.py <command> [options]`.

Common rules: reads `pyproject.toml` from the repository root (`--root`, default `.`); stdlib +
`packaging` only; exit code `0` = check passed, `1` = check failed (message on stderr, one line
per problem, prefixed `error:`), `2` = usage error. Typed, black/flake8/mypy clean, unit tests
in `tests/tooling/test_release_tools.py` with network calls mocked.

| Command | Arguments | Success output (stdout) | Fails when |
|---|---|---|---|
| `check-tag` | `TAG` (e.g. `v1.2.0`) | `version=1.2.0` and `prerelease=true\|false` lines (written to `$GITHUB_OUTPUT` when set) | no `v` prefix; not valid PEP 440; not normalized (e.g. `v1.2.0-RC1`); differs from `project.version` |
| `check-unpublished` | `VERSION`; `--index {testpypi,pypi,both}` (default `both`) | `ok` | version exists on a checked index (HTTP 200 on `/pypi/fhirpath/<version>/json`); network error after 3 retries |
| `check-matrix` | — | `ok: 3.14, 3.15` | blocking versions in `.github/workflows/ci.yml` test matrix ≠ stable classifiers; same for `.travis.yml` (non-`allow_failures` entries, `-dev` suffix stripped); `requires-python` lower bound ≠ lowest classifier; `mypy.ini` `python_version` ≠ lowest classifier; `[tool.black] target_version` ≠ `['py3XX']` of the lowest classifier |
| `release-notes` | `VERSION`; `--history` (default `HISTORY.rst`) | the body of the `VERSION (date)` section, RST unchanged. For a pre-release (`1.1.0rc1`) without its own section, the `1.1.0` section is used even if it is `(unreleased)` | no section for `VERSION` (or, for a pre-release, for its base version); section still says `(unreleased)`; empty section |
| `check-lint-policy` | `VERSION`; `--lint-all-blocking {true,false}` | `ok` | `VERSION >= 1.1.0` and `--lint-all-blocking false` |
| `verify-digests` | `VERSION`; `--sums` (default `dist/SHA256SUMS`); `--index {testpypi,pypi}` | `ok` | any file missing on the index or digest differs |

Examples:

```console
$ python scripts/release_tools.py check-tag v1.0.1rc1
version=1.0.1rc1
prerelease=true

$ python scripts/release_tools.py check-tag 1.0.1
error: tag '1.0.1' must start with 'v' (expected 'v1.0.1')
```
