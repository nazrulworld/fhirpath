# _*_ coding: utf-8 _*_
"""pytest hooks for the FHIRPath conformance suite.

Loaded through ``tests/conformance/conftest.py``; in an environment without the
search-test dependencies run
``python -m pytest tests/conformance --noconftest -p tests.conformance.plugin``.

Set ``FHIRPATH_CONFORMANCE_UPDATE_BASELINE=1`` to rewrite
``data/known_failures.txt`` from the cases executed in this session (cases not
executed, e.g. deselected with ``-k``, keep their current entry).
"""

import collections
import os
from typing import Dict

from tests.conformance.suite import KNOWN_FAILURES_FILE, known_failures

GROUP_PROPERTY = "fhirpath_group"
UPDATE_BASELINE_ENV = "FHIRPATH_CONFORMANCE_UPDATE_BASELINE"

# case name -> passed?, filled in by the test function
RESULTS: Dict[str, bool] = {}


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "conformance: official FHIRPath conformance suite (fhir-test-cases)"
    )


def pytest_sessionfinish(session, exitstatus):
    if not os.environ.get(UPDATE_BASELINE_ENV) or not RESULTS:
        return
    failing = set(known_failures())
    failing.difference_update(name for name, ok in RESULTS.items() if ok)
    failing.update(name for name, ok in RESULTS.items() if not ok)
    header = (
        "# FHIRPath conformance cases this engine does not pass yet.\n"
        "# Listed cases are xfail; a listed case that starts passing fails the run\n"
        "# until it is removed. Regenerate with %s=1.\n" % UPDATE_BASELINE_ENV
    )
    KNOWN_FAILURES_FILE.write_text(
        header + "".join(name + "\n" for name in sorted(failing)), encoding="utf-8"
    )
    known_failures.cache_clear()


def pytest_terminal_summary(terminalreporter, exitstatus, config):
    per_group = collections.defaultdict(collections.Counter)
    for outcome in ("passed", "failed", "xfailed", "skipped"):
        for report in terminalreporter.stats.get(outcome, []):
            if report.when not in ("call", "setup") or (
                report.when == "setup" and outcome != "skipped"
            ):
                continue
            group = dict(report.user_properties).get(GROUP_PROPERTY)
            if group is not None:
                per_group[group][outcome] += 1
    if not per_group:
        return

    total = sum(per_group.values(), collections.Counter())
    runnable = total["passed"] + total["failed"] + total["xfailed"]
    terminalreporter.section("FHIRPath conformance")
    if config.option.verbose > 0:
        for group in sorted(per_group):
            counts = per_group[group]
            ran = counts["passed"] + counts["failed"] + counts["xfailed"]
            terminalreporter.write_line(
                "  %-34s %3d/%-3d passed%s"
                % (
                    group,
                    counts["passed"],
                    ran,
                    ", %d skipped" % counts["skipped"] if counts["skipped"] else "",
                )
            )
    terminalreporter.write_line(
        "passed %d of %d runnable cases (%.1f%%); known failures %d, "
        "new failures/stale baseline %d, skipped %d"
        % (
            total["passed"],
            runnable,
            100.0 * total["passed"] / runnable if runnable else 0.0,
            total["xfailed"],
            total["failed"],
            total["skipped"],
        )
    )
