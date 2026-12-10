"""The Elasticsearch engine used by the examples (imported by the other scripts).

``ElasticsearchEngine`` is abstract: it does not know your index name, how your documents
are laid out or which URL your FHIR API has. A subclass answers four questions.

FHIR release: R4. Backend: Elasticsearch 7.17. Install: ``fhirpath`` and
``elasticsearch[async]>=7.17,<8``. Server address: ``FHIRPATH_DOCS_ES_URL``.
"""

import logging
import os
from typing import Any, Dict, Optional

import yarl

from fhirpath.enums import FHIR_VERSION
from fhirpath.search.connectors import create_connection
from fhirpath.search.engine import dialect_factory
from fhirpath.search.engine.es import (
    AsyncElasticsearchEngine,
    ElasticsearchEngine,
    ElasticsearchEngineBase,
)

URL = yarl.URL(os.environ.get("FHIRPATH_DOCS_ES_URL", "http://localhost:9200"))
INDEX = "fhirpath_docs_examples"

# Generating mappings reads the FHIR specification; its loader logs harmless warnings.
logging.getLogger("fhirspec").setLevel(logging.ERROR)


# [start:engine]
class IndexLayout(ElasticsearchEngineBase):
    """How the documents are stored: one index; each document has one field
    ``<type>_resource`` holding the resource, e.g. ``patient_resource``."""

    _mappings: Dict[str, Any] = {}

    def get_index_name(self, resource_type: Optional[str] = None) -> str:
        return INDEX

    def calculate_field_index_name(self, resource_type: str) -> str:
        return f"{resource_type.lower()}_resource"

    def get_mapping(self, resource_type: str) -> Dict[str, Any]:
        """Mapping of one resource type, generated from the FHIR specification."""
        if not IndexLayout._mappings:
            IndexLayout._mappings = self.generate_mappings(
                reference_analyzer="fhir_reference_analyzer"
            )
        return IndexLayout._mappings[resource_type]

    def current_url(self) -> yarl.URL:
        return yarl.URL("https://fhir.example.org/fhir/")  # your FHIR base URL


class Engine(IndexLayout, ElasticsearchEngine):
    pass


class AsyncEngine(IndexLayout, AsyncElasticsearchEngine):
    pass


# [end:engine]


# [start:connect]
def make_engine() -> Engine:
    connection = create_connection(
        f"es://@{URL.host}:{URL.port}/", "elasticsearch.Elasticsearch"
    )
    return Engine(FHIR_VERSION.R4, lambda engine: connection, dialect_factory)


def make_async_engine() -> AsyncEngine:
    connection = create_connection(
        f"es://@{URL.host}:{URL.port}/", "elasticsearch.AsyncElasticsearch"
    )
    return AsyncEngine(FHIR_VERSION.R4, lambda engine: connection, dialect_factory)


# [end:connect]
