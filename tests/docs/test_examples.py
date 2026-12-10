# _*_ coding: utf-8 _*_
"""Run every documentation example script and compare its output with the page.

Each complete example in ``docs/examples`` is a script ``<name>.py`` with its exact
standard output in ``<name>.out``. The documentation includes both files, so this test
is what keeps the published code and output true (FR-028, FR-029).

* FHIRPath examples need no service and run in the default test run.
* PostgreSQL examples are marked ``postgresql`` and use the shared PostgreSQL 18.7
  service (``fhirbase_pg``); they work only in the schema ``fhirpath_docs``.
* Elasticsearch examples use the shared Elasticsearch 7.17 service (``es``); they work
  only in the index ``fhirpath_docs_examples``.

To update an expected output on purpose, run ``python <script>.py > <script>.out``
and review the diff.
"""

import importlib.util
import os
import pathlib
import subprocess
import sys
from types import ModuleType
from typing import Dict, Iterator, List, Optional, Tuple

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
EXAMPLES = REPO / "docs" / "examples"
SERVICE_DIRS = {
    EXAMPLES / "search" / "postgresql": "postgresql",
    EXAMPLES / "search" / "elasticsearch": "elasticsearch",
}
# Helper modules: imported by the examples, not examples themselves.
HELPERS = {"__init__", "load", "engine", "searches"}


def _service(path: pathlib.Path) -> Optional[str]:
    for directory, service in SERVICE_DIRS.items():
        if directory in path.parents:
            return service
    return None


def _examples() -> List[Tuple[pathlib.Path, Optional[str]]]:
    """``(expected output file, service)`` for every example.

    Discovery starts from the ``.out`` files, so an expected output written before
    its script exists is collected too, and fails (test first).
    """
    return [
        (out, _service(out))
        for out in sorted(EXAMPLES.rglob("*.out"))
        if out.stem not in HELPERS
    ]


def _id(item: Tuple[pathlib.Path, Optional[str]]) -> str:
    out, service = item
    return f"{service or 'fhirpath'}-{out.relative_to(EXAMPLES).with_suffix('')}"


def _run(script: pathlib.Path, env: Dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(script)],
        cwd=REPO,
        env={**os.environ, "PYTHONIOENCODING": "utf-8", **env},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=600,
    )


def _check(out: pathlib.Path, env: Dict[str, str]) -> None:
    script = out.with_suffix(".py")
    if not script.exists():
        pytest.fail(f"script missing: {script.relative_to(REPO)}")
    result = _run(script, env)
    assert result.returncode == 0, result.stderr
    assert result.stdout == out.read_text(encoding="utf-8"), (
        f"{script.relative_to(REPO)} printed something else than "
        f"{out.relative_to(REPO)}; regenerate it with "
        f"`python {script.relative_to(REPO)} > {out.relative_to(REPO)}` "
        "if the change is intended."
    )


def _load(directory: pathlib.Path, env: Dict[str, str]) -> None:
    result = _run(directory / "load.py", env)
    assert result.returncode == 0, result.stderr


# --- fixtures -----------------------------------------------------------------------


@pytest.fixture(scope="session")
def docs_pg_env(fhirbase_pg) -> Iterator[Dict[str, str]]:
    host, port = fhirbase_pg
    env = {"FHIRPATH_DOCS_PG_DSN": f"postgresql://postgres@{host}:{port}/fhir_db"}
    _load(EXAMPLES / "search" / "postgresql", env)
    yield env


@pytest.fixture(scope="session")
def docs_es_env(es) -> Iterator[Dict[str, str]]:
    host, port = es
    env = {"FHIRPATH_DOCS_ES_URL": f"http://{host}:{port}"}
    _load(EXAMPLES / "search" / "elasticsearch", env)
    yield env


# --- tests --------------------------------------------------------------------------

FHIRPATH = [item for item in _examples() if item[1] is None]
POSTGRESQL = [item for item in _examples() if item[1] == "postgresql"]
ELASTICSEARCH = [item for item in _examples() if item[1] == "elasticsearch"]


@pytest.mark.parametrize("item", FHIRPATH, ids=_id)
def test_fhirpath_example(item):
    _check(item[0], {})


@pytest.mark.postgresql
@pytest.mark.parametrize("item", POSTGRESQL, ids=_id)
def test_postgresql_example(item, docs_pg_env):
    _check(item[0], docs_pg_env)


@pytest.mark.parametrize("item", ELASTICSEARCH, ids=_id)
def test_elasticsearch_example(item, docs_es_env):
    _check(item[0], docs_es_env)


def _searches_module() -> ModuleType:
    path = EXAMPLES / "search" / "searches.py"
    spec = importlib.util.spec_from_file_location("docs_example_searches", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve their module by name
    spec.loader.exec_module(module)
    return module


def test_catalogue_coverage():
    """At least 10 searches per backend, every topic per backend (FR-017, SC-005)."""
    searches = _searches_module()
    names = [search.name for search in searches.SEARCHES]
    assert len(names) == len(set(names)), "search names must be unique"
    for search in searches.SEARCHES:
        assert search.topic in searches.TOPICS, search.name
        assert search.backends <= {searches.PG, searches.ES}, search.name
        assert search.url.startswith(search.resource_type + "?"), search.name
    for backend in (searches.PG, searches.ES):
        supported = searches.for_backend(backend)
        assert len(supported) >= 10, backend
        topics = {search.topic for search in supported}
        assert topics == set(searches.TOPICS), (backend, set(searches.TOPICS) - topics)
