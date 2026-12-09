"""Unit tests for scripts/release_tools.py.

Contract: specs/001-release-ci-pipeline/contracts/release-tools-cli.md. No test touches the
network; ``urllib.request.urlopen`` is mocked.
"""

import io
import json
import textwrap
import urllib.error
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, Iterable, List, Optional, Sequence

import pytest

# --- helpers


def write_project(
    root: Path,
    *,
    version: str = "1.0.0",
    requires_python: str = ">=3.14",
    pythons: Sequence[str] = ("3.14", "3.15"),
    black_target: Sequence[str] = ("py314",),
    mypy_version: str = "3.14",
    ci_matrix: Optional[List[Dict[str, Any]]] = None,
    travis_python: Sequence[str] = ("3.14", "3.15"),
    travis_allow_failures: Sequence[str] = ("3.16-dev",),
) -> Path:
    classifiers = "\n".join(
        f'    "Programming Language :: Python :: {v}",' for v in pythons
    )
    targets = ", ".join(f"'{t}'" for t in black_target)
    (root / "pyproject.toml").write_text(
        textwrap.dedent("""\
            [project]
            name = "fhirpath"
            version = "{version}"
            requires-python = "{requires_python}"
            classifiers = [
                "Programming Language :: Python :: 3",
                "Programming Language :: Python :: 3 :: Only",
            {classifiers}
                "Typing :: Typed",
            ]

            [tool.black]
            target_version = [{targets}]
            """).format(
            version=version,
            requires_python=requires_python,
            classifiers=classifiers,
            targets=targets,
        )
    )
    (root / "mypy.ini").write_text(f"[mypy]\npython_version = {mypy_version}\n")

    if ci_matrix is None:
        ci_matrix = [
            {"python": "3.14"},
            {"python": "3.15"},
            {"python": "3.16", "experimental": True},
        ]
    workflows = root / ".github" / "workflows"
    workflows.mkdir(parents=True, exist_ok=True)
    include_lines = []
    for entry in ci_matrix:
        for i, (key, value) in enumerate(entry.items()):
            rendered = f'"{value}"' if isinstance(value, str) else str(value).lower()
            prefix = "          - " if i == 0 else "            "
            include_lines.append(f"{prefix}{key}: {rendered}")
    include = "\n".join(include_lines)
    (workflows / "ci.yml").write_text(
        "name: CI\n"
        "on: [push]\n"
        "jobs:\n"
        "  test:\n"
        "    strategy:\n"
        "      matrix:\n"
        "        include:\n"
        f"{include}\n"
    )

    travis_lines = ["language: python", "python:"]
    travis_lines += [f'  - "{v}"' for v in travis_python]
    if travis_allow_failures:
        travis_lines += ["jobs:", "  include:"]
        travis_lines += [f'    - python: "{v}"' for v in travis_allow_failures]
        travis_lines += ["  allow_failures:"]
        travis_lines += [f'    - python: "{v}"' for v in travis_allow_failures]
    (root / ".travis.yml").write_text("\n".join(travis_lines) + "\n")
    return root


def run(rt: ModuleType, argv: Iterable[str]) -> int:
    return rt.main(list(argv))


class FakeResponse(io.BytesIO):
    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def http_error(url: str, code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(url, code, "status", {}, None)  # type: ignore[arg-type]


def pypi_payload(files: Dict[str, str]) -> bytes:
    return json.dumps(
        {"urls": [{"filename": f, "digests": {"sha256": d}} for f, d in files.items()]}
    ).encode()


@pytest.fixture
def no_sleep(rt: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rt, "RETRY_DELAY", 0)


# --- skeleton (T006)


def test_unknown_command_is_usage_error(rt: ModuleType) -> None:
    with pytest.raises(SystemExit) as exc:
        run(rt, ["no-such-command"])
    assert exc.value.code == 2


def test_missing_command_is_usage_error(rt: ModuleType) -> None:
    with pytest.raises(SystemExit) as exc:
        run(rt, [])
    assert exc.value.code == 2


def test_load_project_reads_metadata(rt: ModuleType, tmp_path: Path) -> None:
    write_project(tmp_path, version="2.3.4", pythons=("3.15", "3.14"))
    info = rt.load_project(tmp_path)
    assert info.version == "2.3.4"
    assert info.requires_python == ">=3.14"
    # sorted numerically, generic "3" and "3 :: Only" classifiers ignored
    assert info.python_versions == ("3.14", "3.15")


def test_root_option_is_used(
    rt: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_project(tmp_path, version="1.0.0")
    assert run(rt, ["--root", str(tmp_path), "check-tag", "v1.0.0"]) == 0
    assert "version=1.0.0" in capsys.readouterr().out


# --- check-matrix (T008)


def test_check_matrix_ok(
    rt: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_project(tmp_path)
    assert run(rt, ["--root", str(tmp_path), "check-matrix"]) == 0
    assert capsys.readouterr().out.strip() == "ok: 3.14, 3.15"


def test_check_matrix_travis_dev_suffix_is_stripped(
    rt: ModuleType, tmp_path: Path
) -> None:
    write_project(tmp_path, travis_python=("3.14", "3.15-dev"))
    assert run(rt, ["--root", str(tmp_path), "check-matrix"]) == 0


def test_check_matrix_ci_drift(
    rt: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_project(tmp_path, ci_matrix=[{"python": "3.14"}])
    assert run(rt, ["--root", str(tmp_path), "check-matrix"]) == 1
    err = capsys.readouterr().err
    assert "error:" in err and "ci.yml" in err and "3.15" in err


def test_check_matrix_experimental_entry_is_not_blocking(
    rt: ModuleType, tmp_path: Path
) -> None:
    write_project(
        tmp_path,
        ci_matrix=[
            {"python": "3.14"},
            {"python": "3.15", "experimental": True},
        ],
    )
    assert run(rt, ["--root", str(tmp_path), "check-matrix"]) == 1


def test_check_matrix_travis_drift(
    rt: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_project(tmp_path, travis_python=("3.14",))
    assert run(rt, ["--root", str(tmp_path), "check-matrix"]) == 1
    assert ".travis.yml" in capsys.readouterr().err


def test_check_matrix_requires_python_drift(
    rt: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_project(tmp_path, requires_python=">=3.11")
    assert run(rt, ["--root", str(tmp_path), "check-matrix"]) == 1
    assert "requires-python" in capsys.readouterr().err


def test_check_matrix_mypy_drift(
    rt: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_project(tmp_path, mypy_version="3.10")
    assert run(rt, ["--root", str(tmp_path), "check-matrix"]) == 1
    assert "mypy.ini" in capsys.readouterr().err


def test_check_matrix_black_drift(
    rt: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_project(tmp_path, black_target=("py310",))
    assert run(rt, ["--root", str(tmp_path), "check-matrix"]) == 1
    assert "black" in capsys.readouterr().err


def test_check_matrix_reports_every_problem(
    rt: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_project(tmp_path, mypy_version="3.10", black_target=("py310",))
    assert run(rt, ["--root", str(tmp_path), "check-matrix"]) == 1
    errors = [
        ln for ln in capsys.readouterr().err.splitlines() if ln.startswith("error:")
    ]
    assert len(errors) == 2


def test_repository_matrix_is_consistent(rt: ModuleType) -> None:
    """The real repository files must agree with each other (FR-007)."""
    root = Path(__file__).resolve().parents[2]
    assert run(rt, ["--root", str(root), "check-matrix"]) == 0


# --- check-tag (T024)


@pytest.mark.parametrize(
    "version, tag, prerelease",
    [("1.2.0", "v1.2.0", "false"), ("1.2.0rc1", "v1.2.0rc1", "true")],
)
def test_check_tag_ok(
    rt: ModuleType,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    version: str,
    tag: str,
    prerelease: str,
) -> None:
    write_project(tmp_path, version=version)
    outputs = tmp_path / "github_output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(outputs))
    assert run(rt, ["--root", str(tmp_path), "check-tag", tag]) == 0
    expected = [f"version={version}", f"prerelease={prerelease}"]
    assert capsys.readouterr().out.splitlines() == expected
    assert outputs.read_text().splitlines() == expected


def test_check_tag_without_v_prefix(
    rt: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_project(tmp_path, version="1.2.0")
    assert run(rt, ["--root", str(tmp_path), "check-tag", "1.2.0"]) == 1
    assert "expected 'v1.2.0'" in capsys.readouterr().err


@pytest.mark.parametrize("tag", ["v1.2.0-RC1", "vfoo", "v1.2.0+local"])
def test_check_tag_rejects_invalid_or_unnormalized(
    rt: ModuleType, tmp_path: Path, tag: str
) -> None:
    write_project(tmp_path, version="1.2.0rc1")
    assert run(rt, ["--root", str(tmp_path), "check-tag", tag]) == 1


def test_check_tag_must_match_project_version(
    rt: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_project(tmp_path, version="1.0.0")
    assert run(rt, ["--root", str(tmp_path), "check-tag", "v9.9.9"]) == 1
    err = capsys.readouterr().err
    assert "9.9.9" in err and "1.0.0" in err


# --- check-unpublished (T025)


def test_check_unpublished_ok_when_absent_everywhere(
    rt: ModuleType, mocker: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    urlopen = mocker.patch(
        "urllib.request.urlopen",
        side_effect=lambda url, **kw: (_ for _ in ()).throw(http_error(url, 404)),
    )
    assert run(rt, ["check-unpublished", "1.0.1"]) == 0
    assert capsys.readouterr().out.strip() == "ok"
    urls = [c.args[0] for c in urlopen.call_args_list]
    assert urls == [
        "https://test.pypi.org/pypi/fhirpath/1.0.1/json",
        "https://pypi.org/pypi/fhirpath/1.0.1/json",
    ]


@pytest.mark.parametrize("published_on", ["testpypi", "pypi"])
def test_check_unpublished_fails_when_present(
    rt: ModuleType, mocker: Any, capsys: pytest.CaptureFixture[str], published_on: str
) -> None:
    def fake(url: str, **kw: Any) -> FakeResponse:
        is_test = "test.pypi.org" in url
        if (published_on == "testpypi") == is_test:
            return FakeResponse(pypi_payload({}))
        raise http_error(url, 404)

    mocker.patch("urllib.request.urlopen", side_effect=fake)
    assert run(rt, ["check-unpublished", "1.0.1"]) == 1
    assert published_on in capsys.readouterr().err


def test_check_unpublished_single_index(rt: ModuleType, mocker: Any) -> None:
    urlopen = mocker.patch("urllib.request.urlopen", side_effect=http_error("x", 404))
    assert run(rt, ["check-unpublished", "1.0.1", "--index", "pypi"]) == 0
    assert urlopen.call_count == 1


def test_check_unpublished_retries_network_errors(
    rt: ModuleType, mocker: Any, no_sleep: None, capsys: pytest.CaptureFixture[str]
) -> None:
    urlopen = mocker.patch(
        "urllib.request.urlopen", side_effect=urllib.error.URLError("down")
    )
    assert run(rt, ["check-unpublished", "1.0.1", "--index", "testpypi"]) == 1
    assert urlopen.call_count == 3
    assert "testpypi" in capsys.readouterr().err


# --- verify-digests (T025)


def write_sums(path: Path, files: Dict[str, str]) -> Path:
    path.write_text("".join(f"{d}  {f}\n" for f, d in files.items()))
    return path


FILES = {
    "fhirpath-1.0.1-py3-none-any.whl": "a" * 64,
    "fhirpath-1.0.1.tar.gz": "b" * 64,
}


def test_verify_digests_ok(rt: ModuleType, mocker: Any, tmp_path: Path) -> None:
    sums = write_sums(tmp_path / "SHA256SUMS", FILES)
    mocker.patch(
        "urllib.request.urlopen", return_value=FakeResponse(pypi_payload(FILES))
    )
    assert (
        run(rt, ["verify-digests", "1.0.1", "--sums", str(sums), "--index", "pypi"])
        == 0
    )


def test_verify_digests_missing_file(
    rt: ModuleType, mocker: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sums = write_sums(tmp_path / "SHA256SUMS", FILES)
    only_wheel = {k: v for k, v in FILES.items() if k.endswith(".whl")}
    mocker.patch(
        "urllib.request.urlopen", return_value=FakeResponse(pypi_payload(only_wheel))
    )
    assert run(rt, ["verify-digests", "1.0.1", "--sums", str(sums)]) == 1
    assert "fhirpath-1.0.1.tar.gz" in capsys.readouterr().err


def test_verify_digests_mismatch(
    rt: ModuleType, mocker: Any, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sums = write_sums(tmp_path / "SHA256SUMS", FILES)
    changed = dict(FILES, **{"fhirpath-1.0.1.tar.gz": "c" * 64})
    mocker.patch(
        "urllib.request.urlopen", return_value=FakeResponse(pypi_payload(changed))
    )
    assert run(rt, ["verify-digests", "1.0.1", "--sums", str(sums)]) == 1
    assert "digest" in capsys.readouterr().err


def test_verify_digests_version_not_found(
    rt: ModuleType, mocker: Any, tmp_path: Path
) -> None:
    sums = write_sums(tmp_path / "SHA256SUMS", FILES)
    mocker.patch("urllib.request.urlopen", side_effect=http_error("x", 404))
    assert run(rt, ["verify-digests", "1.0.1", "--sums", str(sums)]) == 1


# --- release-notes (T026)

HISTORY = """\
=======
History
=======

1.1.0 (unreleased)
------------------

- Something new.


1.0.0 (2026-12-10)
------------------

Breaking

- Python 3.14 or newer is required.

- Release through GitHub Actions.


0.10.5 (2020-12-17)
-------------------

- Old entry.
"""


def test_release_notes_returns_section_body(
    rt: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    history = tmp_path / "HISTORY.rst"
    history.write_text(HISTORY)
    assert run(rt, ["release-notes", "1.0.0", "--history", str(history)]) == 0
    assert capsys.readouterr().out == (
        "Breaking\n\n"
        "- Python 3.14 or newer is required.\n\n"
        "- Release through GitHub Actions.\n"
    )


def test_release_notes_unreleased_fails(
    rt: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    history = tmp_path / "HISTORY.rst"
    history.write_text(HISTORY)
    assert run(rt, ["release-notes", "1.1.0", "--history", str(history)]) == 1
    assert "unreleased" in capsys.readouterr().err


def test_release_notes_prerelease_uses_base_version_section(
    rt: ModuleType, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """``v1.1.0rc1`` is cut while HISTORY.rst still says ``1.1.0 (unreleased)``."""
    history = tmp_path / "HISTORY.rst"
    history.write_text(HISTORY)
    assert run(rt, ["release-notes", "1.1.0rc1", "--history", str(history)]) == 0
    assert capsys.readouterr().out == "- Something new.\n"


def test_release_notes_prerelease_without_any_section_fails(
    rt: ModuleType, tmp_path: Path
) -> None:
    history = tmp_path / "HISTORY.rst"
    history.write_text(HISTORY)
    assert run(rt, ["release-notes", "3.0.0rc1", "--history", str(history)]) == 1


def test_release_notes_missing_version_fails(rt: ModuleType, tmp_path: Path) -> None:
    history = tmp_path / "HISTORY.rst"
    history.write_text(HISTORY)
    assert run(rt, ["release-notes", "2.0.0", "--history", str(history)]) == 1


# --- check-lint-policy (T026)


@pytest.mark.parametrize(
    "version, blocking, code",
    [
        ("1.1.0", "false", 1),
        ("1.1.0rc1", "false", 1),
        ("1.0.5", "false", 0),
        ("1.1.0", "true", 0),
    ],
)
def test_check_lint_policy(
    rt: ModuleType, version: str, blocking: str, code: int
) -> None:
    argv = ["check-lint-policy", version, "--lint-all-blocking", blocking]
    assert run(rt, argv) == code
