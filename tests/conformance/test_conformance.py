# _*_ coding: utf-8 _*_
"""Official FHIRPath conformance suite (FHIR/fhir-test-cases, r5/fhirpath).

Cases listed in ``data/known_failures.txt`` are expected to fail (xfail); any
other case must pass. See ``tests/conformance/README.rst``.
"""

import pytest

from tests.conformance.plugin import GROUP_PROPERTY, RESULTS
from tests.conformance.suite import (
    ConformanceCase,
    known_failures,
    load_cases,
    run_case,
)

pytestmark = pytest.mark.conformance

CASES = load_cases()


@pytest.mark.parametrize("case", CASES, ids=[case.name for case in CASES])
def test_conformance(case: ConformanceCase, request):
    request.node.user_properties.append((GROUP_PROPERTY, case.group))
    reason = case.skip_reason()
    if reason:
        pytest.skip(reason)

    outcome = run_case(case)
    if outcome.skip:
        pytest.skip(outcome.skip)
    RESULTS[case.name] = outcome.passed
    message = "%s\n  expression: %s" % (outcome.detail, case.expression)

    if case.name in known_failures():
        if outcome.passed:
            pytest.fail(
                "%s now passes: remove it from data/known_failures.txt "
                "(or rerun with FHIRPATH_CONFORMANCE_UPDATE_BASELINE=1)" % case.name
            )
        pytest.xfail(message)
    assert outcome.passed, message
