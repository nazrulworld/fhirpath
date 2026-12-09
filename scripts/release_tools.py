#!/usr/bin/env python3
"""Release and CI checks for fhirpath, used by the GitHub workflows and runnable locally.

Usage::

    python scripts/release_tools.py [--root DIR] <command> [options]

Commands (contract: specs/001-release-ci-pipeline/contracts/release-tools-cli.md):

``check-tag TAG``
    The tag is ``v`` + a normalized PEP 440 public version equal to ``project.version``.
``check-unpublished VERSION``
    The version is on neither Test PyPI nor PyPI yet.
``check-matrix``
    The blocking Python versions in the GitHub and Travis CI matrices, the classifiers,
    ``requires-python``, ``mypy.ini`` and black's ``target_version`` all agree.
``release-notes VERSION``
    Print the ``HISTORY.rst`` section of a released version.
``check-lint-policy VERSION``
    From 1.1.0 on, the full-code-base lint job must be blocking.
``verify-digests VERSION``
    The files on an index match ``dist/SHA256SUMS`` byte for byte.

Exit codes: 0 check passed, 1 check failed (``error: ...`` lines on stderr), 2 usage error.
Only the standard library and ``packaging`` are required (PyYAML for ``check-matrix``).
"""

from __future__ import annotations

import argparse
import configparser
import json
import os
import re
import sys
import time
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, NoReturn, Optional, Sequence, Tuple

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version

PACKAGE = "fhirpath"
INDEXES: Dict[str, str] = {
    "testpypi": "https://test.pypi.org/pypi",
    "pypi": "https://pypi.org/pypi",
}
RETRIES = 3
RETRY_DELAY = 5.0
HTTP_TIMEOUT = 30
LINT_ALL_BLOCKING_FROM = (1, 1)

CI_WORKFLOW = Path(".github/workflows/ci.yml")
TRAVIS_FILE = Path(".travis.yml")
MYPY_FILE = Path("mypy.ini")

_PY_CLASSIFIER = re.compile(r"^Programming Language :: Python :: (3\.\d+)$")
_HISTORY_HEADING = re.compile(r"^(?P<version>\S+) \((?P<date>[^)]+)\)\s*$")
_UNDERLINE = re.compile(r"^(-{3,}|={3,})\s*$")


class CheckFailed(Exception):
    """One or more checks failed; ``messages`` are printed as ``error:`` lines."""

    def __init__(self, messages: Sequence[str]) -> None:
        super().__init__("; ".join(messages))
        self.messages = list(messages)


def fail(*messages: str) -> NoReturn:
    raise CheckFailed(messages)


def write_outputs(**values: str) -> None:
    """Print ``key=value`` lines and append them to ``$GITHUB_OUTPUT`` when set."""
    lines = [f"{key}={value}" for key, value in values.items()]
    for line in lines:
        print(line)
    output_file = os.environ.get("GITHUB_OUTPUT")
    if output_file:
        with open(output_file, "a", encoding="utf-8") as fh:
            fh.write("".join(f"{line}\n" for line in lines))


def _version_key(python: str) -> Tuple[int, ...]:
    return tuple(int(part) for part in python.split("."))


# --------------------------------------------------------------------------- project


@dataclass(frozen=True)
class ProjectInfo:
    version: str
    requires_python: str
    python_versions: Tuple[str, ...]
    black_target_versions: Tuple[str, ...]


def load_project(root: Path) -> ProjectInfo:
    with open(root / "pyproject.toml", "rb") as fh:
        data = tomllib.load(fh)
    project = data.get("project", {})
    pythons = {
        match.group(1)
        for classifier in project.get("classifiers", [])
        if (match := _PY_CLASSIFIER.match(classifier))
    }
    black = data.get("tool", {}).get("black", {}).get("target_version", [])
    return ProjectInfo(
        version=str(project.get("version", "")),
        requires_python=str(project.get("requires-python", "")),
        python_versions=tuple(sorted(pythons, key=_version_key)),
        black_target_versions=tuple(str(t) for t in black),
    )


def _requires_python_floor(requires_python: str) -> Optional[str]:
    try:
        specifiers = SpecifierSet(requires_python)
    except InvalidSpecifier:
        return None
    floors = [s.version for s in specifiers if s.operator in (">=", "~=")]
    return min(floors, key=_version_key) if floors else None


# --------------------------------------------------------------------------- check-matrix


def _load_yaml(path: Path) -> Any:
    import yaml  # only check-matrix needs PyYAML

    try:
        with open(path, encoding="utf-8") as fh:
            return yaml.safe_load(fh) or {}
    except FileNotFoundError:
        fail(f"{path} does not exist")


def _ci_blocking_pythons(path: Path) -> List[str]:
    try:
        matrix = _load_yaml(path)["jobs"]["test"]["strategy"]["matrix"]
    except KeyError, TypeError:
        fail(f"{path} has no jobs.test.strategy.matrix")
    pythons = [
        str(entry["python"])
        for entry in matrix.get("include", [])
        if "python" in entry and not entry.get("experimental")
    ]
    pythons += [str(p) for p in matrix.get("python", [])]
    return pythons


def _travis_blocking_pythons(path: Path) -> List[str]:
    data = _load_yaml(path)
    jobs = data.get("jobs") or {}
    allowed_failures = {
        str(entry["python"])
        for entry in jobs.get("allow_failures", [])
        if isinstance(entry, dict) and "python" in entry
    }
    pythons = [str(p) for p in data.get("python", [])]
    pythons += [
        str(entry["python"])
        for entry in jobs.get("include", [])
        if isinstance(entry, dict) and "python" in entry
    ]
    return [p.removesuffix("-dev") for p in pythons if p not in allowed_failures]


def _compare(source: str, found: Sequence[str], expected: Sequence[str]) -> List[str]:
    found_sorted = sorted(set(found), key=_version_key)
    if found_sorted == list(expected):
        return []
    return [
        f"{source} tests Python {', '.join(found_sorted) or 'nothing'} as blocking, "
        f"but the classifiers declare {', '.join(expected)}"
    ]


def cmd_check_matrix(args: argparse.Namespace) -> None:
    root: Path = args.root
    project = load_project(root)
    expected = list(project.python_versions)
    if not expected:
        fail(
            "pyproject.toml declares no 'Programming Language :: Python :: 3.X' classifier"
        )
    lowest = expected[0]
    errors: List[str] = []

    errors += _compare(
        str(CI_WORKFLOW), _ci_blocking_pythons(root / CI_WORKFLOW), expected
    )
    errors += _compare(
        str(TRAVIS_FILE), _travis_blocking_pythons(root / TRAVIS_FILE), expected
    )

    floor = _requires_python_floor(project.requires_python)
    if floor != lowest:
        errors.append(
            f"requires-python is '{project.requires_python}', expected '>={lowest}'"
        )

    mypy = configparser.ConfigParser()
    mypy.read(root / MYPY_FILE)
    mypy_version = mypy.get("mypy", "python_version", fallback=None)
    if mypy_version != lowest:
        errors.append(
            f"{MYPY_FILE} python_version is {mypy_version}, expected {lowest}"
        )

    black_lowest = min(
        (t.removeprefix("py") for t in project.black_target_versions),
        key=lambda t: (len(t), t),
        default=None,
    )
    if black_lowest != lowest.replace(".", ""):
        errors.append(
            f"[tool.black] target_version is {list(project.black_target_versions)}, "
            f"expected ['py{lowest.replace('.', '')}']"
        )

    if errors:
        fail(*errors)
    print(f"ok: {', '.join(expected)}")


# --------------------------------------------------------------------------- check-tag


def cmd_check_tag(args: argparse.Namespace) -> None:
    tag: str = args.tag
    if not tag.startswith("v"):
        fail(f"tag '{tag}' must start with 'v' (expected 'v{tag}')")
    text = tag[1:]
    try:
        version = Version(text)
    except InvalidVersion:
        fail(f"tag '{tag}': '{text}' is not a valid PEP 440 version")
    if version.local:
        fail(f"tag '{tag}': local versions ('+{version.local}') cannot be released")
    if str(version) != text:
        fail(f"tag '{tag}' is not normalized (expected 'v{version}')")
    project_version = load_project(args.root).version
    if text != project_version:
        fail(
            f"tag version {text} does not match the project version "
            f"{project_version} in pyproject.toml"
        )
    write_outputs(version=text, prerelease=str(version.is_prerelease).lower())


# --------------------------------------------------------------------------- index access


def _fetch_release(index: str, version: str) -> Optional[Dict[str, Any]]:
    """Return the index's JSON for ``version``, or None when it is not published."""
    url = f"{INDEXES[index]}/{PACKAGE}/{version}/json"
    last_error: Optional[Exception] = None
    for attempt in range(RETRIES):
        if attempt:
            time.sleep(RETRY_DELAY)
        try:
            with urllib.request.urlopen(url, timeout=HTTP_TIMEOUT) as response:
                return dict(json.load(response))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return None
            last_error = exc
        except OSError as exc:  # URLError and TimeoutError are OSErrors
            last_error = exc
    fail(f"could not reach {index} ({url}) after {RETRIES} attempts: {last_error}")


def _selected_indexes(choice: str) -> List[str]:
    return list(INDEXES) if choice == "both" else [choice]


def cmd_check_unpublished(args: argparse.Namespace) -> None:
    published = [
        index
        for index in _selected_indexes(args.index)
        if _fetch_release(index, args.version) is not None
    ]
    if published:
        fail(
            *(
                f"{PACKAGE} {args.version} is already published on {index}; "
                "bump the version and tag again"
                for index in published
            )
        )
    print("ok")


def _read_sums(path: Path) -> Dict[str, str]:
    sums: Dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            digest, filename = line.split(maxsplit=1)
            sums[filename.lstrip("*")] = digest.lower()
    if not sums:
        fail(f"{path} lists no files")
    return sums


def cmd_verify_digests(args: argparse.Namespace) -> None:
    expected = _read_sums(args.sums)
    release = _fetch_release(args.index, args.version)
    if release is None:
        fail(f"{PACKAGE} {args.version} is not published on {args.index}")
    published = {
        str(entry["filename"]): str(entry["digests"]["sha256"]).lower()
        for entry in release.get("urls", [])
    }
    errors = []
    for filename, digest in expected.items():
        if filename not in published:
            errors.append(f"{filename} is missing on {args.index}")
        elif published[filename] != digest:
            errors.append(
                f"{filename} on {args.index} has sha256 digest {published[filename]}, "
                f"expected {digest}"
            )
    for filename in sorted(set(published) - set(expected)):
        errors.append(f"{filename} on {args.index} is not in {args.sums.name}")
    if errors:
        fail(*errors)
    print("ok")


# --------------------------------------------------------------------------- release notes


def _history_section(lines: List[str], wanted: Version) -> Optional[Tuple[str, str]]:
    """Return ``(date, body)`` of the HISTORY.rst section for ``wanted``, if any."""
    headings = [
        (i, match)
        for i, line in enumerate(lines[:-1])
        if (match := _HISTORY_HEADING.match(line)) and _UNDERLINE.match(lines[i + 1])
    ]
    for position, (index, match) in enumerate(headings):
        try:
            if Version(match.group("version")) != wanted:
                continue
        except InvalidVersion:
            continue
        end = headings[position + 1][0] if position + 1 < len(headings) else len(lines)
        body = "\n".join(lines[index + 2 : end]).strip("\n")
        return match.group("date").strip(), body
    return None


def cmd_release_notes(args: argparse.Namespace) -> None:
    version = Version(args.version)
    lines = args.history.read_text(encoding="utf-8").splitlines()
    name = args.history.name
    section = _history_section(lines, version)
    if section is None and version.is_prerelease:
        # A pre-release (1.1.0rc1) is usually cut while the changelog still has
        # "1.1.0 (unreleased)"; publish that section's notes.
        section = _history_section(lines, Version(version.base_version))
        if section is not None:
            section = ("pre-release", section[1])
    if section is None:
        fail(f"{name} has no section for {args.version}")
    date, body = section
    if date.lower() == "unreleased":
        fail(
            f"{name}: {args.version} is still marked (unreleased); set the release date"
        )
    if not body.strip():
        fail(f"{name}: the {args.version} section is empty")
    print(body)


# --------------------------------------------------------------------------- lint policy


def cmd_check_lint_policy(args: argparse.Namespace) -> None:
    version = Version(args.version)
    blocking = args.lint_all_blocking == "true"
    if version.release[:2] >= LINT_ALL_BLOCKING_FROM and not blocking:
        fail(
            f"from {'.'.join(map(str, LINT_ALL_BLOCKING_FROM))}.0 the full code base "
            "lint must block: fix the remaining lint/type errors and set the repository "
            "variable LINT_ALL_BLOCKING=true"
        )
    print("ok")


# --------------------------------------------------------------------------- CLI


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="release_tools.py", description="fhirpath release and CI checks"
    )
    parser.add_argument(
        "--root", type=Path, default=Path("."), help="repository root (default: .)"
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="command")

    def add(
        name: str, func: Callable[[argparse.Namespace], None], help_text: str
    ) -> argparse.ArgumentParser:
        command = sub.add_parser(name, help=help_text)
        command.set_defaults(func=func)
        return command

    command = add("check-tag", cmd_check_tag, "validate a release tag")
    command.add_argument("tag")

    command = add(
        "check-unpublished", cmd_check_unpublished, "version not yet on the indexes"
    )
    command.add_argument("version")
    command.add_argument(
        "--index", choices=["testpypi", "pypi", "both"], default="both"
    )

    add("check-matrix", cmd_check_matrix, "CI matrices agree with package metadata")

    command = add("release-notes", cmd_release_notes, "print a version's changelog")
    command.add_argument("version")
    command.add_argument("--history", type=Path, default=Path("HISTORY.rst"))

    command = add(
        "check-lint-policy", cmd_check_lint_policy, "full lint blocking from 1.1.0"
    )
    command.add_argument("version")
    command.add_argument(
        "--lint-all-blocking", choices=["true", "false"], default="false"
    )

    command = add("verify-digests", cmd_verify_digests, "index files match SHA256SUMS")
    command.add_argument("version")
    command.add_argument("--sums", type=Path, default=Path("dist/SHA256SUMS"))
    command.add_argument("--index", choices=["testpypi", "pypi"], default="pypi")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.func(args)
    except CheckFailed as exc:
        for message in exc.messages:
            print(f"error: {message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
