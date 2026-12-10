"""Build searches in Python with the fluent query language (FQL).

``fhir_search`` turns URL parameters into an FQL query; you can also write the query
yourself. ``Q_(resource_type, engine)`` starts it, ``where()`` adds conditions on
element paths, ``sort()`` and ``limit()`` shape the result. The same queries run on
Elasticsearch with an Elasticsearch engine. Run ``load.py`` first.

FHIR release: R4. Backend: PostgreSQL 18.7+. Install: ``fhirpath[postgresql]`` and
``psycopg[binary]``. Server address: ``FHIRPATH_DOCS_PG_DSN``.
"""

from typing import Any, List

from load import DSN, make_engine

from fhirpath.enums import GroupType, SortOrderType
from fhirpath.search.connectors import create_connection
from fhirpath.search.fql import G_, T_, in_, not_exists_, sort_
from fhirpath.search.query import Q_, QueryBuilder


def show(name: str, url: str, builder: QueryBuilder) -> None:
    result = builder(unrestricted=True).fetchall()
    print(f"### {name}")
    print(f"same as: {url}")
    print(f"total: {result.header.total}")
    ids: List[Any] = [row[0]["id"] for row in result.body]
    if "_sort" not in url:
        ids.sort()  # without a sort the order is up to the database
    for resource_id in ids:
        print(f"  {resource_id}")
    print()


def main() -> None:
    connection = create_connection(DSN)
    engine = make_engine(connection)
    try:
        # [start:equals]
        query = Q_("Patient", engine).where(T_("Patient.gender") == "male")
        # [end:equals]
        show("equals", "Patient?gender=male", query)

        # [start:compare]
        query = Q_("Patient", engine).where(T_("Patient.birthDate") < "1980-01-01")
        # [end:compare]
        show("compare", "Patient?birthdate=lt1980-01-01", query)

        # [start:in]
        query = Q_("Patient", engine).where(in_("Patient.gender", ["female", "other"]))
        # [end:in]
        show("in", "Patient?gender=female,other", query)

        # [start:not-exists]
        query = Q_("Patient", engine).where(not_exists_("Patient.telecom"))
        # [end:not-exists]
        show("not-exists", "Patient?telecom:missing=true", query)

        # [start:same-element]
        same_identifier = G_(
            T_("Patient.identifier.system") == "http://example.org/mrn",
            T_("Patient.identifier.value") == "MRN-002",
            path="Patient.identifier",
            type_=GroupType.COUPLED,  # both conditions on the same identifier
        )
        query = Q_("Patient", engine).where(same_identifier)
        # [end:same-element]
        show(
            "same-element",
            "Patient?identifier=http://example.org/mrn|MRN-002",
            query,
        )

        # [start:sort-limit]
        query = (
            Q_("Patient", engine)
            .sort(sort_("Patient.birthDate", SortOrderType.DESC))
            .limit(2)
        )
        # [end:sort-limit]
        show("sort-limit", "Patient?_sort=-birthdate&_count=2", query)

        # [start:select]
        query = (
            Q_("Patient", engine)
            .select("Patient.id", "Patient.gender")
            .sort(sort_("Patient.birthDate", SortOrderType.ASC))
        )
        rows = query(unrestricted=True).fetchall().body
        # [end:select]
        print("### select")
        print("same as: (no URL form: returns chosen values, not resources)")
        for row in rows:
            print(f"  {list(row)}")
        print()
    finally:
        connection.close()


if __name__ == "__main__":
    main()
