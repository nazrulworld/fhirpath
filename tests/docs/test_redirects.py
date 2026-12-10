# _*_ coding: utf-8 _*_
"""Old documentation addresses keep working after the restructure (FR-009, SC-007).

Needs the ``docs`` extra. The CI ``docs`` job runs this module against the html build
it just made (``FHIRPATH_DOCS_HTML``); without that variable the site is built into a
temporary directory. Skipped when the ``docs`` extra is not installed.
"""

import os
import pathlib
import re
import runpy
from typing import Dict

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
DOCS = REPO / "docs"
TARGET = re.compile(r'http-equiv="refresh" content="0; url=([^"]+)"')


def _redirects() -> Dict[str, str]:
    config = runpy.run_path(str(DOCS / "conf.py"))
    return dict(config["redirects"])


@pytest.fixture(scope="module")
def html(tmp_path_factory) -> pathlib.Path:
    pytest.importorskip("sphinx_reredirects", reason="needs the docs extra")
    built = os.environ.get("FHIRPATH_DOCS_HTML")
    if built:
        return pathlib.Path(built).resolve()
    from sphinx.cmd.build import build_main

    out = tmp_path_factory.mktemp("html")
    assert build_main(["-q", "-b", "html", str(DOCS), str(out)]) == 0
    return out


def test_configured_redirects_resolve(html):
    """Every entry in ``redirects`` is a redirect page to a page that exists."""
    problems = []
    for old in sorted(_redirects()):
        page = html / f"{old}.html"
        if not page.exists():
            problems.append(f"{old}: no redirect page")
            continue
        match = TARGET.search(page.read_text(encoding="utf-8"))
        if not match:
            problems.append(f"{old}: not a redirect page")
            continue
        target = (page.parent / match.group(1).split("#")[0]).resolve()
        if not target.exists():
            problems.append(f"{old}: target {match.group(1)} does not exist")
    assert not problems, "\n".join(problems)


# Every page published before the restructure (FR-009, SC-007).
OLD_PAGES = [
    "readme",
    "installation",
    "usage",
    "postgresql",
    "modules",
    "contributing",
    "authors",
    "history",
    "fhirpath",
    "fhirpath.core",
    "fhirpath.core.functions",
    "fhirpath.core.operators",
    "fhirpath.search",
    "fhirpath.search.connectors",
    "fhirpath.search.connectors.factory",
    "fhirpath.search.dialects",
    "fhirpath.search.engine",
    "fhirpath.search.engine.es",
    "fhirpath.search.engine.postgresql",
    "fhirpath.search.fhirspec",
    "fhirpath.search.fql",
    "fhirpath.search.interfaces",
]


def test_all_old_pages_redirect(html):
    """Every old page is redirected; the moved API pages exist under api/."""
    redirects = _redirects()
    missing = [old for old in OLD_PAGES if old not in redirects]
    assert not missing, f"old pages without a redirect: {missing}"
    api_pages = [old for old in OLD_PAGES if old.startswith("fhirpath")]
    absent = [
        name for name in api_pages if not (html / "api" / f"{name}.html").exists()
    ]
    assert not absent, f"API pages missing under api/: {absent}"
