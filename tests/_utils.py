# _*_ coding: utf-8 _*_
import io
import json
import os
import pathlib
import subprocess
import time
import uuid

import elasticsearch
import yarl
from pytest_docker_fixtures.containers._base import BaseImage

from fhirpath.enums import FHIR_VERSION
from fhirpath.search.engine import dialect_factory
from fhirpath.search.engine.es import AsyncElasticsearchEngine, ElasticsearchEngine
from fhirpath.search.storage import MemoryStorage

__author__ = "Md Nazrul Islam<email2nazrul@gmail.com>"

FHIR_ES_MAPPINGS_CACHE = MemoryStorage()
ES_JSON_MAPPING_DIR = (
    pathlib.Path(os.path.dirname(os.path.abspath(__file__))).parent
    / "static"
    / "fhir"
    / "elasticsearch"
    / "mappings"
    / "R4"
)
FHIR_EXAMPLE_RESOURCES = (
    pathlib.Path(os.path.abspath(__file__)).parent / "_static" / "FHIR"
)
FHIRBASE_STRUCTURE_DIR = (
    pathlib.Path(os.path.dirname(os.path.abspath(__file__))).parent
    / "static"
    / "fhirbase"
)
DOC_TYPE = "_doc"

ES_INDEX_NAME = "fhirpath_elasticsearch_index"
ES_INDEX_NAME_REAL = "fhirpath_elasticsearch_index_1"
IS_TRAVIS = os.environ.get("TRAVIS", "") != ""

# Docker images started by the search test fixtures (tests/fixtures.py). CI pre-pulls
# exactly these, so keep them as the single source of truth.
SERVICE_IMAGES = {
    "elasticsearch": ("docker.elastic.co/elasticsearch/elasticsearch", "7.17.29"),
    "postgresql": ("postgres", "18.7"),
}


class TestElasticsearchEngine(ElasticsearchEngine):
    """ """

    def __init__(self, connection):
        """ """
        ElasticsearchEngine.__init__(
            self, FHIR_VERSION.R4, lambda x: connection, dialect_factory
        )

    def get_index_name(self):
        """ """
        return ES_INDEX_NAME_REAL

    def calculate_field_index_name(self, resource_type):
        """ """
        return "{0}_resource".format(resource_type.lower())

    def get_mapping(self, resource_type):
        """ """
        mapping = fhir_resource_mapping(resource_type)
        return mapping

    def current_url(self):
        """ """
        return yarl.URL("http://nohost/@fhir")

    def extract_hits(self, selects, hits, container):
        """ """
        return ElasticsearchEngine.extract_hits(
            self, selects, hits, container, DOC_TYPE
        )


class TestAsyncElasticsearchEngine(AsyncElasticsearchEngine):
    """ """

    def __init__(self, connection):
        """ """
        ElasticsearchEngine.__init__(
            self, FHIR_VERSION.R4, lambda x: connection, dialect_factory
        )

    def get_index_name(self):
        """ """
        return ES_INDEX_NAME_REAL

    def calculate_field_index_name(self, resource_type):
        """ """
        return "{0}_resource".format(resource_type.lower())

    def get_mapping(self, resource_type):
        """ """
        mapping = fhir_resource_mapping(resource_type)
        return mapping

    def current_url(self):
        """ """
        return yarl.URL("http://nohost/@fhir")

    def extract_hits(self, selects, hits, container):
        """ """
        return ElasticsearchEngine.extract_hits(
            self, selects, hits, container, DOC_TYPE
        )


def has_internet_connection():
    """ """
    try:
        res = subprocess.check_call(["ping", "-c", "1", "8.8.8.8"])
        return res == 0
    except subprocess.CalledProcessError:
        return False


def fhir_resource_mapping(resource_type: str, cache: bool = True):
    """"""
    if resource_type in FHIR_ES_MAPPINGS_CACHE and cache:

        return FHIR_ES_MAPPINGS_CACHE[resource_type]

    filename = f"{resource_type}.mapping.json"

    with io.open(str(ES_JSON_MAPPING_DIR / filename), "r", encoding="utf8") as fp:

        mapping_dict = json.load(fp)
        FHIR_ES_MAPPINGS_CACHE[resource_type] = mapping_dict["mapping"]

    return FHIR_ES_MAPPINGS_CACHE[resource_type]


def load_organizations_data(es_conn, count=1):
    """ """
    added = 0
    conn = es_conn.raw_connection

    while count > added:
        organization_data = _make_index_item("Organization")
        res = conn.create(
            index=ES_INDEX_NAME_REAL,
            id=organization_data["uuid"],
            doc_type=DOC_TYPE,
            body=organization_data,
        )
        assert res["result"] == "created"
        added += 1
        if added % 100 == 0:
            time.sleep(1)

    conn.indices.refresh(index=ES_INDEX_NAME_REAL)


def _setup_es_index(es_conn):
    """ """
    conn = es_conn.raw_connection

    body = {
        "settings": {
            "analysis": {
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
                "char_filter": {},
                "tokenizer": {},
            },
            "index": {
                "mapping": {
                    "total_fields": {"limit": 5000},
                    "depth": {"limit": 50},
                    "nested_fields": {"limit": 500},
                }
            },
        },
        "mappings": {
            "dynamic": False,
            "properties": {
                "access_roles": {"index": True, "store": True, "type": "keyword"},
                "access_users": {"index": True, "store": True, "type": "keyword"},
                "depth": {"type": "integer"},
                "elastic_index": {"index": True, "store": True, "type": "keyword"},
                "id": {"index": True, "store": True, "type": "keyword"},
                "uuid": {"index": True, "store": True, "type": "keyword"},
            },
        },
    }

    org_mapping = fhir_resource_mapping("Organization")
    patient_mapping = fhir_resource_mapping("Patient")
    practitioner_mapping = fhir_resource_mapping("Practitioner")
    medicationrequest_mapping = fhir_resource_mapping("MedicationRequest")
    chargeitem_mapping = fhir_resource_mapping("ChargeItem")
    observation_mapping = fhir_resource_mapping("Observation")
    task_mapping = fhir_resource_mapping("Task")
    encounter_mapping = fhir_resource_mapping("Encounter")
    careplan_mapping = fhir_resource_mapping("CarePlan")
    documentreference_mapping = fhir_resource_mapping("DocumentReference")

    body["mappings"]["properties"]["organization_resource"] = org_mapping
    body["mappings"]["properties"]["patient_resource"] = patient_mapping
    body["mappings"]["properties"]["practitioner_resource"] = practitioner_mapping
    body["mappings"]["properties"][
        "medicationrequest_resource"
    ] = medicationrequest_mapping
    body["mappings"]["properties"]["chargeitem_resource"] = chargeitem_mapping
    body["mappings"]["properties"]["observation_resource"] = observation_mapping
    body["mappings"]["properties"]["task_resource"] = task_mapping
    body["mappings"]["properties"]["encounter_resource"] = encounter_mapping
    body["mappings"]["properties"]["careplan_resource"] = careplan_mapping
    body["mappings"]["properties"][
        "documentreference_resource"
    ] = documentreference_mapping

    conn.indices.create(ES_INDEX_NAME_REAL, body=body)
    conn.indices.refresh(index=ES_INDEX_NAME_REAL)


def _make_index_item(resource_type):
    """ """

    id_prefix = "2c1|"
    uuid_ = uuid.uuid4().hex

    tpl = {
        "access_roles": [
            "guillotina.Reader",
            "guillotina.Reviewer",
            "guillotina.Owner",
            "guillotina.Editor",
            "guillotina.ContainerAdmin",
        ],
        "access_users": ["root"],
        "depth": 2,
        "elastic_index": "{0}__{1}-{2}".format(
            ES_INDEX_NAME, resource_type.lower(), uuid_
        ),
        "id": None,
        "uuid": id_prefix + uuid_,
    }

    with open(str(FHIR_EXAMPLE_RESOURCES / (resource_type + ".json")), "r") as fp:
        data = json.load(fp)

    tpl["id"] = data["id"]
    tpl[resource_type.lower() + "_resource"] = data

    return tpl


def _load_es_data(es_conn):
    """ """
    conn = es_conn.raw_connection
    organization_data = _make_index_item("Organization")

    res = conn.index(
        index=ES_INDEX_NAME_REAL,
        id=organization_data["uuid"],
        doc_type=DOC_TYPE,
        body=organization_data,
    )
    assert res["result"] == "created"

    patient_data = _make_index_item("Patient")

    res = conn.create(
        index=ES_INDEX_NAME_REAL,
        id=patient_data["uuid"],
        doc_type=DOC_TYPE,
        body=patient_data,
    )
    assert res["result"] == "created"

    practitioner_data = _make_index_item("Practitioner")

    res = conn.create(
        index=ES_INDEX_NAME_REAL,
        id=practitioner_data["uuid"],
        doc_type=DOC_TYPE,
        body=practitioner_data,
    )
    assert res["result"] == "created"

    medicationrequest_data = _make_index_item("MedicationRequest")

    res = conn.create(
        index=ES_INDEX_NAME_REAL,
        id=medicationrequest_data["uuid"],
        doc_type=DOC_TYPE,
        body=medicationrequest_data,
    )
    assert res["result"] == "created"

    chargeitem_data = _make_index_item("ChargeItem")

    res = conn.create(
        index=ES_INDEX_NAME_REAL,
        id=chargeitem_data["uuid"],
        doc_type=DOC_TYPE,
        body=chargeitem_data,
    )
    assert res["result"] == "created"

    observation_data = _make_index_item("Observation")

    res = conn.create(
        index=ES_INDEX_NAME_REAL,
        id=observation_data["uuid"],
        doc_type=DOC_TYPE,
        body=observation_data,
    )
    assert res["result"] == "created"

    task_data = _make_index_item("Task")

    res = conn.create(
        index=ES_INDEX_NAME_REAL,
        id=task_data["uuid"],
        doc_type=DOC_TYPE,
        body=task_data,
    )
    assert res["result"] == "created"

    encounter_data = _make_index_item("Encounter")

    res = conn.create(
        index=ES_INDEX_NAME_REAL,
        id=encounter_data["uuid"],
        doc_type=DOC_TYPE,
        body=encounter_data,
    )
    assert res["result"] == "created"

    careplan_data = _make_index_item("CarePlan")

    res = conn.create(
        index=ES_INDEX_NAME_REAL,
        id=careplan_data["uuid"],
        doc_type=DOC_TYPE,
        body=careplan_data,
    )
    assert res["result"] == "created"

    documentreference_data = _make_index_item("DocumentReference")

    res = conn.create(
        index=ES_INDEX_NAME_REAL,
        id=documentreference_data["uuid"],
        doc_type=DOC_TYPE,
        body=documentreference_data,
    )
    assert res["result"] == "created"

    conn.indices.refresh(index=ES_INDEX_NAME_REAL)


def _cleanup_es(conn, prefix=""):
    """RAW ES Connection"""
    for alias in (conn.cat.aliases()).splitlines():
        name, index = alias.split()[:2]
        if name[0] == "." or index[0] == ".":
            # ignore indexes that start with .
            continue
        if name.startswith(prefix):
            try:
                conn.indices.delete_alias(index, name)
                conn.indices.delete(index)
            except elasticsearch.exceptions.AuthorizationException:
                pass
    for index in (conn.cat.indices()).splitlines():
        _, _, index_name = index.split()[:3]
        if index_name[0] == ".":
            # ignore indexes that start with .
            continue
        if index_name.startswith(prefix):
            try:
                conn.indices.delete(index_name)
            except elasticsearch.exceptions.AuthorizationException:
                pass


class Postgresql(BaseImage):
    name = "postgresql"
    port = 5432

    def check(self):
        import psycopg

        try:
            with psycopg.connect(
                f"dbname=fhir_db user=postgres host={self.host} "
                f"port={self.get_port()}",
                connect_timeout=2,
            ) as conn:
                conn.execute("SELECT 1").fetchone()
            return True
        except psycopg.OperationalError:
            return False


pg_image = Postgresql()


def _init_fhirbase_structure(connection):
    """ """
    struc_file = FHIRBASE_STRUCTURE_DIR / "fhirbase-4.0.0.sql"
    with io.open(str(struc_file)) as fp:
        struc = fp.read()

    with connection.get_cursor(commit=True) as cursor:
        cursor.execute(struc)


# --- PostgreSQL search backend (spec 002) ------------------------------------------

# Resource tables indexed by the PostgreSQL test fixtures: Appendix A of
# specs/002-postgres-search-dialect/spec.md plus Endpoint (PractitionerRole:endpoint)
PG_SEARCH_TYPES = (
    "AllergyIntolerance",
    "Condition",
    "DocumentReference",
    "Endpoint",
    "Immunization",
    "Medication",
    "MedicationRequest",
    "MedicationStatement",
    "Observation",
    "OperationDefinition",
    "Patient",
    "Practitioner",
    "PractitionerRole",
    "Provenance",
)

IPA_FIXTURES = FHIR_EXAMPLE_RESOURCES / "ipa" / "ipa_fixtures.json"


def _pg_engine_classes():
    """Test engines (imported lazily: psycopg is an optional dependency)."""
    from fhirpath.search.engine.postgresql import AsyncPostgresEngine, PostgresEngine

    class TestPostgresEngine(PostgresEngine):
        def current_url(self):
            return yarl.URL("http://localhost/fhir/")

    class TestAsyncPostgresEngine(AsyncPostgresEngine):
        def current_url(self):
            return yarl.URL("http://localhost/fhir/")

    return TestPostgresEngine, TestAsyncPostgresEngine


def pg_insert_resource(cursor, resource, ts, txid, status="created"):
    """Store ``resource`` the fhirbase way: id, resourceType and
    meta.lastUpdated/versionId live in columns, not in the JSON document."""
    from psycopg import sql
    from psycopg.types.json import Jsonb

    document = dict(resource)
    resource_id = document.pop("id")
    resource_type = document.pop("resourceType")
    meta = dict(document.pop("meta", {}) or {})
    meta.pop("lastUpdated", None)
    meta.pop("versionId", None)
    if meta:
        document["meta"] = meta
    cursor.execute(
        sql.SQL(
            "INSERT INTO {} (id, txid, ts, resource_type, status, resource) "
            "VALUES (%s, %s, %s, %s, %s, %s)"
        ).format(sql.Identifier("public", resource_type.lower())),
        [resource_id, txid, ts, resource_type, status, Jsonb(document)],
    )


def load_ipa_pg_data(connection):
    """Replace the IPA fixture rows (fixed ts/txid: constitution II)."""
    from psycopg import sql

    with io.open(str(IPA_FIXTURES), encoding="utf-8") as fp:
        entries = json.load(fp)["entries"]
    with connection.get_cursor(commit=True) as cursor:
        for resource_type in PG_SEARCH_TYPES:
            cursor.execute(
                sql.SQL("TRUNCATE {}").format(
                    sql.Identifier("public", resource_type.lower())
                )
            )
        for entry in entries:
            pg_insert_resource(cursor, entry["resource"], entry["ts"], entry["txid"])
    return entries


# --- Elasticsearch / PostgreSQL parity (spec 002, SC-002) ------------------------

ES_PARITY_INDEX = "fhirpath_parity_index"


def _parity_es_engine_class():
    class ParityElasticsearchEngine(TestElasticsearchEngine):
        """ES engine over the IPA fixture, with generated mappings."""

        _mappings: dict = {}

        def get_index_name(self):
            return ES_PARITY_INDEX

        def get_mapping(self, resource_type):
            if not self._mappings:
                type(self)._mappings = self.generate_mappings(
                    reference_analyzer="fhir_reference_analyzer"
                )
            return self._mappings[resource_type]

    return ParityElasticsearchEngine


def load_ipa_es_data(es_connection):
    """Index the IPA fixture in ``ES_PARITY_INDEX`` (fresh index)."""
    conn = es_connection.raw_connection
    engine = _parity_es_engine_class()(es_connection)
    with io.open(str(IPA_FIXTURES), encoding="utf-8") as fp:
        entries = json.load(fp)["entries"]
    analysis = {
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
    }
    properties = {
        f"{rt.lower()}_resource": engine.get_mapping(rt) for rt in PG_SEARCH_TYPES
    }
    if conn.indices.exists(index=ES_PARITY_INDEX):
        conn.indices.delete(index=ES_PARITY_INDEX)
    conn.indices.create(
        index=ES_PARITY_INDEX,
        body={
            "settings": {
                "analysis": analysis,
                "index": {
                    "mapping": {
                        "total_fields": {"limit": 20000},
                        "depth": {"limit": 50},
                        "nested_fields": {"limit": 2000},
                    }
                },
            },
            "mappings": {"dynamic": False, "properties": properties},
        },
    )
    for entry in entries:
        resource = dict(entry["resource"])
        resource["meta"] = {
            "lastUpdated": entry["ts"],
            "versionId": str(entry["txid"]),
        }
        conn.index(
            index=ES_PARITY_INDEX,
            id=f"{resource['resourceType']}/{resource['id']}",
            body={f"{resource['resourceType'].lower()}_resource": resource},
        )
    conn.indices.refresh(index=ES_PARITY_INDEX)
    return engine
