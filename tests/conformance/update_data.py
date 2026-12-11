# _*_ coding: utf-8 _*_
"""Refresh the vendored FHIRPath conformance data from FHIR/fhir-test-cases.

Usage (from the repository root)::

    python -m tests.conformance.update_data            # latest master
    python -m tests.conformance.update_data <commit>   # a specific commit

Downloads ``r5/fhirpath/tests-fhir-r5.xml`` and every ``inputfile`` it
references, records the commit in ``data/SOURCE.txt``, and removes inputs that
are no longer referenced. Afterwards regenerate the baseline with
``FHIRPATH_CONFORMANCE_UPDATE_BASELINE=1`` and review the diff.
"""

import json
import sys
import urllib.request
import xml.etree.ElementTree as ET

from tests.conformance.suite import DATA_DIR, INPUT_DIR, TEST_FILE

REPO = "FHIR/fhir-test-cases"
RAW = "https://raw.githubusercontent.com/%s/%s/%s"
SOURCE_FILE = DATA_DIR / "SOURCE.txt"


def _get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as response:  # noqa: S310
        return response.read()


def resolve_commit(ref: str) -> str:
    url = "https://api.github.com/repos/%s/commits/%s" % (REPO, ref)
    return json.loads(_get(url))["sha"]


def main(ref: str = "master") -> None:
    sha = resolve_commit(ref)
    xml = _get(RAW % (REPO, sha, "r5/fhirpath/tests-fhir-r5.xml"))
    root = ET.fromstring(xml)
    inputs = sorted(
        {name for t in root.iter() if (name := t.get("inputfile")) is not None}
    )

    INPUT_DIR.mkdir(parents=True, exist_ok=True)
    TEST_FILE.write_bytes(xml)
    for name in inputs:
        (INPUT_DIR / name).write_bytes(_get(RAW % (REPO, sha, "r5/" + name)))
    for stale in INPUT_DIR.iterdir():
        if stale.name not in inputs:
            stale.unlink()

    SOURCE_FILE.write_text(
        "Source:  https://github.com/%s (Apache License 2.0)\n"
        "Commit:  %s\n"
        "Files:   r5/fhirpath/tests-fhir-r5.xml -> tests-fhir-r5.xml\n"
        "         r5/<inputfile>                -> input/<inputfile>\n"
        "Refresh: python -m tests.conformance.update_data [commit]\n" % (REPO, sha),
        encoding="utf-8",
    )
    print("fhir-test-cases @ %s: %d input files" % (sha, len(inputs)))


if __name__ == "__main__":
    main(*sys.argv[1:2])
