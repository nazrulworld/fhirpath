"""Create the sample index and index the sample data.

Run this once before the other Elasticsearch examples. It works only on the index
``fhirpath_docs_examples``, which it deletes and recreates, so it can run repeatedly.

fhirpath does not create indexes or store documents: your application does. This
script shows what the index must look like.

FHIR release: R4. Backend: Elasticsearch 7.17. Install: ``fhirpath`` and
``elasticsearch[async]>=7.17,<8``. Server address: ``FHIRPATH_DOCS_ES_URL``.
"""

import json
import pathlib
from typing import Any, Dict

from engine import INDEX, make_engine

DATA = pathlib.Path(__file__).resolve().parents[2] / "data" / "sample-data.json"
TYPES = [
    "Organization",
    "Practitioner",
    "Patient",
    "Encounter",
    "Observation",
    "Condition",
]

# [start:settings]
SETTINGS: Dict[str, Any] = {
    "analysis": {
        # Reference values ("Patient/pat-1", absolute URLs) are indexed whole and by id,
        # so that both "Patient/pat-1" and "pat-1" match.
        "analyzer": {
            "fhir_reference_analyzer": {
                "tokenizer": "keyword",
                "filter": ["fhir_reference_filter"],
            },
        },
        "filter": {
            "fhir_reference_filter": {
                "type": "pattern_capture",
                "preserve_original": True,
                "patterns": [r"(?:\w+\/)?(https?\:\/\/.*|[a-zA-Z0-9_-]+)"],
            },
        },
    },
    # FHIR resources have many (nested) fields
    "index": {
        "mapping": {
            "total_fields": {"limit": 20000},
            "depth": {"limit": 50},
            "nested_fields": {"limit": 2000},
        }
    },
}
# [end:settings]


def main() -> None:
    engine = make_engine()
    es = engine.connection.raw_connection
    bundle = json.loads(DATA.read_text(encoding="utf-8"))
    try:
        # [start:index]
        mappings = {
            "dynamic": False,
            "properties": {
                engine.calculate_field_index_name(t): engine.get_mapping(t)
                for t in TYPES
            },
        }
        if es.indices.exists(index=INDEX):
            es.indices.delete(index=INDEX)
        es.indices.create(index=INDEX, settings=SETTINGS, mappings=mappings)
        # [end:index]

        # [start:documents]
        for number, entry in enumerate(bundle["entry"], start=1):
            resource = dict(entry["resource"])
            # meta.lastUpdated is what _lastUpdated searches (fixed for the examples)
            resource["meta"] = {
                "versionId": "1",
                "lastUpdated": f"2024-06-01T12:{number:02d}:00Z",
            }
            field = engine.calculate_field_index_name(resource["resourceType"])
            es.index(
                index=INDEX,
                id=f"{resource['resourceType']}/{resource['id']}",
                document={field: resource},
            )
        es.indices.refresh(index=INDEX)
        # [end:documents]
        version = es.info()["version"]["number"]
        print(f"Elasticsearch {version}; index {INDEX}")
        print(f"Indexed {len(bundle['entry'])} resources of {', '.join(TYPES)}")
    finally:
        es.close()


if __name__ == "__main__":
    main()
