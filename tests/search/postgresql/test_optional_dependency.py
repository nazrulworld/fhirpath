# _*_ coding: utf-8 _*_
"""T015: SC-006 / FR-018 - without psycopg the library still works, and the
PostgreSQL backend fails with an ImportError naming the extra."""

import subprocess
import sys
import textwrap

BLOCK_PSYCOPG = textwrap.dedent("""
    import importlib.abc
    import sys

    class Blocker(importlib.abc.MetaPathFinder):
        def find_spec(self, name, path=None, target=None):
            if name == "psycopg" or name.startswith(("psycopg.", "psycopg_pool")):
                raise ModuleNotFoundError(f"No module named {name!r}")
            return None

    sys.meta_path.insert(0, Blocker())
    """)


def _run(code: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", BLOCK_PSYCOPG + textwrap.dedent(code)],
        capture_output=True,
        text=True,
        timeout=300,
    )


def test_library_works_without_psycopg():
    result = _run("""
        import fhirpath
        from fhirpath.search.query import Q_
        from fhirpath.search.engine.es import ElasticsearchEngine
        from fhirpath.search.dialects.elasticsearch import ElasticSearchDialect
        from fhirpath.enums import TotalMode
        print("ok")
        """)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "ok"


def test_postgresql_backend_names_the_extra():
    result = _run("""
        try:
            import fhirpath.search.engine.postgresql
        except ImportError as exc:
            print(exc)
        """)
    assert result.returncode == 0, result.stderr
    assert "fhirpath[postgresql]" in result.stdout
