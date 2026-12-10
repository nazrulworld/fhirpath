# _*_ coding: utf-8 _*_
"""T061: SC-004 benchmark - run explicitly with ``pytest -m benchmark``.

100,000 resources per type in a separate ``bench`` schema (fhirbase-shaped
tables), then every patient-scoped Appendix A search 20 times. Asserts:

* p95 latency of each search (end to end through ``fhir_search``) < 500 ms;
* neither the custom plan nor the generic plan (what prepared statements get)
  sequentially scans a resource table.

Reference hardware for the latency target: 4 CPU cores, 16 GB RAM, SSD, database
on the same host (spec SC-004).
"""

import json
import random
import re
import statistics
import time

import pytest
from psycopg import sql

from fhirpath.enums import FHIR_VERSION

from ..._utils import _pg_engine_classes

pytestmark = [pytest.mark.postgresql, pytest.mark.benchmark]

ROWS = 100_000
PATIENTS = 10_000
SCHEMA = "bench"
TYPES = (
    "AllergyIntolerance",
    "Condition",
    "DocumentReference",
    "Immunization",
    "MedicationRequest",
    "MedicationStatement",
    "Observation",
    "Patient",
)

GENERATORS = {
    "Patient": """jsonb_build_object(
        'gender', (ARRAY['male','female','other','unknown'])[1 + g % 4],
        'birthDate', (date '1930-01-01' + (g % 30000))::text,
        'identifier', jsonb_build_array(jsonb_build_object('system','http://a',
            'value', g::text)),
        'name', jsonb_build_array(jsonb_build_object(
            'family', (ARRAY['Hansen','Jensen','Nielsen','Sørensen',
                'Straße'])[1 + g % 5] || (g % 997),
            'given', jsonb_build_array('Anne' || (g % 50)))))""",
    "Observation": """jsonb_build_object(
        'status', (ARRAY['final','amended','preliminary'])[1 + g % 3],
        'subject', jsonb_build_object('reference', 'Patient/p' || (g % {patients})),
        'category', jsonb_build_array(jsonb_build_object('coding', jsonb_build_array(
            jsonb_build_object('system',
                'http://terminology.hl7.org/CodeSystem/observation-category',
                               'code', (ARRAY['vital-signs','laboratory',
                                   'social-history'])[1 + g % 3])))),
        'code', jsonb_build_object('coding', jsonb_build_array(
            jsonb_build_object('system','http://loinc.org','code', (ARRAY['8867-4',
                '2339-0','8310-5','29463-7'])[1 + g % 4]))),
        'effectiveDateTime',
            to_char(timestamp '2015-01-01' + (g % 3650) * interval '1 day',
            'YYYY-MM-DD"T"HH24:MI:SS"Z"'))""",
    "Condition": """jsonb_build_object(
        'subject', jsonb_build_object('reference', 'Patient/p' || (g % {patients})),
        'clinicalStatus', jsonb_build_object('coding',
            jsonb_build_array(jsonb_build_object(
            'system','http://terminology.hl7.org/CodeSystem/condition-clinical',
            'code', (ARRAY['active','resolved','inactive'])[1 + g % 3]))),
        'category', jsonb_build_array(jsonb_build_object('coding',
            jsonb_build_array(jsonb_build_object(
            'code', (ARRAY['problem-list-item','encounter-diagnosis'])[1 + g % 2])))),
        'code', jsonb_build_object('coding', jsonb_build_array(jsonb_build_object(
            'system','http://snomed.info/sct','code', (1000 + g % 500)::text))),
        'onsetDateTime', (date '2000-01-01' + (g % 8000))::text)""",
    "DocumentReference": """jsonb_build_object(
        'status', 'current',
        'subject', jsonb_build_object('reference', 'Patient/p' || (g % {patients})),
        'type', jsonb_build_object('coding', jsonb_build_array(jsonb_build_object(
            'system','http://loinc.org','code', (ARRAY['34133-9',
                '18842-5'])[1 + g % 2]))),
        'category', jsonb_build_array(jsonb_build_object('coding',
            jsonb_build_array(jsonb_build_object(
            'code','clinical-note')))),
        'date', to_char(timestamp '2015-01-01' + (g % 3650) * interval '1 day',
            'YYYY-MM-DD"T"HH24:MI:SS"Z"'),
        'content', jsonb_build_array(jsonb_build_object('attachment',
            jsonb_build_object(
            'contentType', (ARRAY['application/pdf','text/plain'])[1 + g % 2])))) """,
    "Immunization": """jsonb_build_object(
        'status', 'completed',
        'patient', jsonb_build_object('reference', 'Patient/p' || (g % {patients})),
        'vaccineCode', jsonb_build_object('coding',
            jsonb_build_array(jsonb_build_object('code','208'))),
        'occurrenceDateTime', (date '2010-01-01' + (g % 4000))::text)""",
    "MedicationRequest": """jsonb_build_object(
        'status', (ARRAY['active','stopped','completed'])[1 + g % 3],
        'intent', (ARRAY['order','plan'])[1 + g % 2],
        'subject', jsonb_build_object('reference', 'Patient/p' || (g % {patients})),
        'medicationCodeableConcept', jsonb_build_object('coding',
            jsonb_build_array(jsonb_build_object('code', (g % 300)::text))),
        'authoredOn', (date '2012-01-01' + (g % 4000))::text)""",
    "MedicationStatement": """jsonb_build_object(
        'status', (ARRAY['active','completed'])[1 + g % 2],
        'subject', jsonb_build_object('reference', 'Patient/p' || (g % {patients})),
        'medicationCodeableConcept', jsonb_build_object('coding',
            jsonb_build_array(jsonb_build_object('code', (g % 300)::text))))""",
    "AllergyIntolerance": """jsonb_build_object(
        'patient', jsonb_build_object('reference', 'Patient/p' || (g % {patients})),
        'clinicalStatus', jsonb_build_object('coding',
            jsonb_build_array(jsonb_build_object(
            'code', (ARRAY['active','inactive'])[1 + g % 2]))))""",
}

SEARCHES = [
    ("Patient", lambda p: (("identifier", f"http://a|{p}"),)),
    ("Patient", lambda p: (("family", "sorensen1"), ("gender", "female"))),
    ("Patient", lambda p: (("birthdate", "1980-05-01"), ("family", "hansen"))),
    ("Observation", lambda p: (("patient", f"p{p}"), ("category", "vital-signs"))),
    (
        "Observation",
        lambda p: (("patient", f"p{p}"), ("code", "http://loinc.org|8867-4")),
    ),
    (
        "Observation",
        lambda p: (
            ("patient", f"p{p}"),
            ("category", "laboratory"),
            ("date", "ge2018"),
        ),
    ),
    ("Condition", lambda p: (("patient", f"p{p}"), ("clinical-status", "active"))),
    ("Condition", lambda p: (("patient", f"p{p}"), ("onset-date", "ge2005"))),
    (
        "DocumentReference",
        lambda p: (("patient", f"p{p}"), ("category", "clinical-note")),
    ),
    (
        "DocumentReference",
        lambda p: (("patient", f"p{p}"), ("type", "34133-9"), ("date", "ge2016")),
    ),
    ("Immunization", lambda p: (("patient", f"p{p}"), ("date", "ge2012"))),
    ("MedicationRequest", lambda p: (("patient", f"p{p}"), ("intent", "order"))),
    ("MedicationStatement", lambda p: (("patient", f"p{p}"), ("status", "active"))),
    (
        "AllergyIntolerance",
        lambda p: (("patient", f"p{p}"), ("clinical-status", "active")),
    ),
]


@pytest.fixture(scope="module")
def bench_engine(pg_connection):
    from fhirpath.search.engine.postgresql import PostgresSearchConfig, setup

    config = PostgresSearchConfig(schema=SCHEMA, resource_types=TYPES)
    with pg_connection.get_cursor(commit=True) as cursor:
        cursor.execute(
            sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(SCHEMA))
        )
        cursor.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(SCHEMA)))
        for resource_type in TYPES:
            cursor.execute(
                sql.SQL("CREATE TABLE {} (LIKE {} INCLUDING ALL)").format(
                    sql.Identifier(SCHEMA, resource_type.lower()),
                    sql.Identifier("public", resource_type.lower()),
                )
            )
    setup(pg_connection, FHIR_VERSION.R4, config=config, resource_types=TYPES)
    started = time.monotonic()
    for resource_type in TYPES:
        prefix = "p" if resource_type == "Patient" else resource_type[:2].lower()
        document = sql.SQL(GENERATORS[resource_type].format(patients=PATIENTS))
        with pg_connection.get_cursor(commit=True) as cursor:
            cursor.execute(
                sql.SQL(
                    "INSERT INTO {t} (id, txid, ts, resource_type, status, resource) "
                    "SELECT {prefix} || g, g, "
                    "timestamptz '2025-01-01' + g * interval '1 second', "
                    "{rtype}, 'created', {doc} FROM generate_series(0, {n}) g"
                ).format(
                    t=sql.Identifier(SCHEMA, resource_type.lower()),
                    prefix=sql.Literal(prefix),
                    rtype=sql.Literal(resource_type),
                    doc=document,
                    n=sql.Literal(ROWS - 1),
                )
            )
    with pg_connection.get_cursor(commit=True) as cursor:
        cursor.execute("SET maintenance_work_mem = '256MB'")
        cursor.execute(sql.SQL("ANALYZE"))
    print(f"\nbench data loaded in {time.monotonic() - started:.1f}s")

    engine_class, _ = _pg_engine_classes()
    engine = engine_class(FHIR_VERSION.R4, lambda e: pg_connection, None, config)
    yield engine
    with pg_connection.get_cursor(commit=True) as cursor:
        cursor.execute(
            sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(SCHEMA))
        )


def _seq_scans(plan, tables):
    found = []
    if plan.get("Node Type") == "Seq Scan" and plan.get("Relation Name") in tables:
        found.append(plan["Relation Name"])
    for child in plan.get("Plans", []):
        found.extend(_seq_scans(child, tables))
    return found


def _generic(statement):
    """SQL text with ``$n`` placeholders for ``EXPLAIN (GENERIC_PLAN)``."""
    counter = iter(range(1, 10_000))
    text = re.sub(r"%s", lambda m: f"${next(counter)}", statement)
    return text.replace("%%", "%")


@pytest.mark.parametrize("resource_type, make_params", SEARCHES)
def test_latency_and_plans(bench_engine, pg_connection, resource_type, make_params):
    from fhirpath.search.search import Search, SearchContext, fhir_search

    rng = random.Random(42)
    # warm-up: the first search of a type builds its path registry and loads
    # the SearchParameter definitions (one-off cost, not steady state)
    fhir_search(
        SearchContext(bench_engine, resource_type),
        params=make_params(1),
        response_as_dict=True,
    )
    timings = []
    for _ in range(20):
        params = make_params(rng.randrange(PATIENTS))
        started = time.perf_counter()
        fhir_search(
            SearchContext(bench_engine, resource_type),
            params=params,
            response_as_dict=True,
        )
        timings.append((time.perf_counter() - started) * 1000)
    p95 = statistics.quantiles(timings, n=20)[-1]
    print(
        f"\n{resource_type} {make_params(0)} p95={p95:.1f}ms "
        f"median={statistics.median(timings):.1f}ms"
    )
    assert p95 < 500, f"p95 {p95:.1f} ms"

    search = Search(SearchContext(bench_engine, resource_type), params=make_params(7))
    search.chained_references = []
    compiled = bench_engine._compile(search.build()._query, True)
    tables = {t.lower() for t in TYPES}
    with pg_connection.get_cursor() as cursor:
        cursor.execute(
            sql.SQL("EXPLAIN (FORMAT JSON) {}").format(compiled.sql), compiled.params
        )
        custom = cursor.fetchone()[0]
        cursor.execute(
            sql.SQL(
                "EXPLAIN (GENERIC_PLAN, FORMAT JSON) "
                + _generic(compiled.sql.as_string())
            )
        )
        generic = cursor.fetchone()[0]
    for name, plan in (("custom", custom), ("generic", generic)):
        if isinstance(plan, str):
            plan = json.loads(plan)
        assert _seq_scans(plan[0]["Plan"], tables) == [], f"{name} plan: {plan}"
