"""Sphinx configuration for the fhirpath documentation.

The site uses the Furo theme. Pages are reStructuredText; complete examples live in
``docs/examples`` as runnable scripts that ``tests/docs`` executes, and pages include
them with ``literalinclude``. Build with warnings as errors::

    sphinx-build -W --keep-going -b doctest docs docs/_build/doctest
    sphinx-build -W --keep-going -b html    docs docs/_build/html
"""

import os
import sys

import fhirpath

sys.path.insert(0, os.path.abspath(".."))

# -- General configuration ---------------------------------------------------

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.viewcode",
    "sphinx.ext.doctest",
    "sphinx_design",
    "sphinx_copybutton",
    "sphinx_reredirects",
]

# Optional search backends imported at module level. autodoc imports these modules
# against mocks when the backend drivers are not installed.
autodoc_mock_imports = ["elasticsearch", "psycopg", "psycopg_pool"]

# CI builds with ``-W``. Several classes share names (``Engine``, ``type``) across
# subpackages, which makes Sphinx warn that a type annotation has more than one target;
# that is ambiguity, not a broken reference, so it is not treated as an error.
suppress_warnings = ["ref.python"]

templates_path = ["_templates"]
source_suffix = {".rst": "restructuredtext"}
root_doc = "index"

# ``examples`` holds scripts and data that pages include; they are not pages.
exclude_patterns = ["_build", "examples", "Thumbs.db", ".DS_Store"]

project = "fhirpath"
copyright = "2019-2026, Md Nazrul Islam"
author = "Md Nazrul Islam"
version = fhirpath.__version__
release = fhirpath.__version__
language = "en"

# -- Doctest -----------------------------------------------------------------

# Only explicit ``.. doctest::`` / ``.. testcode::`` blocks on documentation pages are
# run. Bare ``>>>`` blocks in API docstrings are illustrations that depend on earlier
# context, so they are not collected. Every page is self-contained: snippets import what
# they use on the page itself.
doctest_test_doctest_blocks = ""
doctest_global_setup = ""

# -- HTML output ---------------------------------------------------------------

html_theme = "furo"
html_title = "fhirpath"
html_baseurl = "https://nazrul.dk/fhirpath/"
html_static_path = ["_static"]
html_css_files = ["custom.css"]
html_theme_options = {
    "light_css_variables": {
        "color-brand-primary": "#c8102e",
        "color-brand-content": "#a50d26",
    },
    "dark_css_variables": {
        "color-brand-primary": "#ff6b7f",
        "color-brand-content": "#ff8a9a",
    },
    "source_repository": "https://github.com/nazrulworld/fhirpath/",
    "source_branch": "main",
    "source_directory": "docs/",
}
pygments_style = "friendly"
pygments_dark_style = "monokai"
htmlhelp_basename = "fhirpathdoc"

# -- Copy button ---------------------------------------------------------------

copybutton_prompt_text = r">>> |\.\.\. |\$ "
copybutton_prompt_is_regexp = True

# -- Redirects (old page -> new page) ------------------------------------------
# An entry is added in the same change that removes its old page: sphinx-reredirects
# cannot redirect a page that still exists. tests/docs/test_redirects.py checks them.

redirects: dict[str, str] = {
    "contributing": "project/contributing.html",
    "authors": "project/authors.html",
    "history": "project/changelog.html",
    "postgresql": "fhir-search/postgresql/index.html",
    "usage": "fhir-search/elasticsearch/index.html",
    "modules": "api/index.html",
    "readme": "index.html",
    "installation": "getting-started/installation.html",
}
# The API pages moved from the root into api/.
redirects.update(
    {
        name: f"api/{name}.html"
        for name in [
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
    }
)
