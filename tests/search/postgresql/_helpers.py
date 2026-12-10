# _*_ coding: utf-8 _*_
"""Helpers shared by the PostgreSQL tests."""

import json
import pathlib

IPA_FIXTURES = (
    pathlib.Path(__file__).resolve().parents[2]
    / "_static"
    / "FHIR"
    / "ipa"
    / "ipa_fixtures.json"
)


def load_ipa_entries():
    """The IPA fixture entries: ``{"ts", "txid", "resource"}`` dicts."""
    with IPA_FIXTURES.open(encoding="utf-8") as fp:
        return json.load(fp)["entries"]


class _NoConnection:
    """Connection stand-in for unit tests: compiling needs no database."""

    statement_timeout = "30s"

    @classmethod
    def is_async(cls):
        return False


def make_unit_engine(config=None):
    """A PostgresEngine whose connection must never be used."""
    from fhirpath.enums import FHIR_VERSION
    from fhirpath.search.engine.postgresql import PostgresEngine

    return PostgresEngine(FHIR_VERSION.R4, lambda engine: _NoConnection(), None, config)


def compile_search(resource_type, params, config=None, engine=None):
    """``CompiledQuery`` of a FHIR search, without a database."""
    from fhirpath.search.search import Search, SearchContext

    engine = engine or make_unit_engine(config)
    search = Search(SearchContext(engine, resource_type), params=params)
    search.chained_references = []
    query = search.build()._query
    return engine._compile(query, unrestricted=True)


def sql_text(compiled):
    """SQL text of a compiled query (values stay out of it: they are params)."""
    return compiled.sql.as_string()


def search_ids(engine, resource_type, params):
    """Sorted ids of the ``match`` entries of a FHIR search (sync engine)."""
    from fhirpath.search.search import SearchContext, fhir_search

    bundle = fhir_search(
        SearchContext(engine, resource_type), params=params, response_as_dict=True
    )
    return _ids(bundle), bundle


async def async_search_ids(engine, resource_type, params):
    """Sorted ids of the ``match`` entries of a FHIR search (async engine)."""
    from fhirpath.search.search import SearchContext, fhir_search

    bundle = await fhir_search(
        SearchContext(engine, resource_type), params=params, response_as_dict=True
    )
    return _ids(bundle), bundle


def _ids(bundle):
    return sorted(
        entry["resource"]["id"]
        for entry in bundle.get("entry", [])
        if entry.get("search", {}).get("mode", "match") == "match"
    )
