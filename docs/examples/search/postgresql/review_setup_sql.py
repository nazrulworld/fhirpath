"""Generate the search setup script for review, without touching a database.

``generate_setup_sql()`` returns the exact SQL that ``setup()`` runs. Hand it to your
database administrator or to your migration tooling. This script lists the objects
it creates; pass a file name to also write the full script::

    python review_setup_sql.py fhirpath-setup.sql

FHIR release: R4. Backend: PostgreSQL 18.7+ (no connection needed). Install:
``fhirpath[postgresql]``.
"""

import pathlib
import re
import sys
from typing import List, Tuple

from fhirpath.enums import FHIR_VERSION
from fhirpath.search.engine.postgresql import PostgresSearchConfig, generate_setup_sql

OBJECT = re.compile(
    r"^CREATE (?:OR REPLACE )?(?P<kind>EXTENSION|TABLE|INDEX|FUNCTION|TRIGGER)"
    r"(?: IF NOT EXISTS)? (?P<name>[\w\".]+)"
    r"(?: ON (?P<table>[\w\".]+)(?: USING (?P<method>\w+))?)?",
    re.MULTILINE,
)
TRIGGER_TABLE = re.compile(r" ON ([\w\".]+) FOR EACH")


def objects(script: str) -> List[Tuple[str, str, str]]:
    """``(kind, name, detail)`` of every object the script creates."""
    found = []
    for match in OBJECT.finditer(script):
        kind = match["kind"].lower()
        name = match["name"].replace('"', "")
        detail = ""
        if kind == "index":
            table = match["table"].replace('"', "").rsplit(".", 1)[-1]
            detail = f"{match['method'] or 'btree'} on {table}"
        elif kind == "trigger":
            rest = script[match.end() : script.index("\n", match.end())]
            on = TRIGGER_TABLE.search(rest)
            if on:
                detail = "on " + on[1].replace('"', "").rsplit(".", 1)[-1]
        found.append((kind, name, detail))
    return sorted(found)


def main() -> None:
    # [start:generate]
    script = generate_setup_sql(
        FHIR_VERSION.R4,
        PostgresSearchConfig(schema="fhirpath_docs"),
        resource_types=["Patient"],
    )
    # [end:generate]
    if len(sys.argv) > 1:
        pathlib.Path(sys.argv[1]).write_text(script, encoding="utf-8")
    print("Objects created by setup() for Patient in schema fhirpath_docs:")
    for kind, name, detail in objects(script):
        print(f"  {kind:<10}{name:<44}{detail}".rstrip())


if __name__ == "__main__":
    main()
