===============================
FHIRPath conformance test suite
===============================

Runs the official FHIRPath test cases (``r5/fhirpath/tests-fhir-r5.xml`` from
`FHIR/fhir-test-cases <https://github.com/FHIR/fhir-test-cases>`_, Apache-2.0)
against this engine. The data is vendored in ``data/``; the pinned upstream
commit is recorded in ``data/SOURCE.txt``.

Running
-------

::

    python -m pytest tests/conformance -v      # per-group summary at the end

In an environment without the search-test dependencies (elasticsearch,
aiohttp, docker fixtures) skip the top-level ``tests/conftest.py``::

    python -m pytest tests/conformance --noconftest -p tests.conformance.plugin

The run ends with a line such as::

    passed 1182 of 1186 runnable cases (99.7%); known failures 4, ...

Baseline (ratchet)
------------------

``data/known_failures.txt`` lists the cases the engine does not pass yet. They
are reported as ``xfail``. Any case **not** listed must pass, so regressions
fail the build; a listed case that starts passing also fails the build until
it is removed, so progress is locked in. After fixing engine behaviour::

    FHIRPATH_CONFORMANCE_UPDATE_BASELINE=1 python -m pytest tests/conformance

Only cases executed in that session are updated, so ``-k`` can be used to
refresh a subset. Review the diff of ``known_failures.txt`` before committing.

Scoring rules
-------------

* ``invalid="syntax"`` / ``"execution"``: the engine must raise one of its
  FHIRPath errors: ``EvaluationError`` or an ANTLR recognition error. Any other
  exception (``AttributeError``, ``NotImplementedError``, ``ValueError`` for an
  unknown function, ...) is treated as a crash and fails the case.
* ``invalid="semantic"``: static type-check errors, which the specification
  makes optional; an error **or** the listed lenient output is accepted. With
  no listed output an error or empty is accepted; when the engine returns a
  value instead, only a static type checker could reject the expression and the
  case is skipped.
* ``context="..."``: the expression is evaluated on each item the context
  expression selects (e.g. ``Observation.effective``), so ``$this`` is that
  item while ``%resource`` stays the input resource.
* ``predicate="true"``: the result is converted to a single Boolean.
* Output order matters unless the case declares ``ordered="false"``.
* Values are compared by expected type: Booleans and integers must be real
  ``bool``/``int``; decimals compare numerically; date/time values must keep
  the expected precision and timezone; calendar units match singular or plural.

Skipped cases
-------------

* ``mode="cda"`` (CDA documents) and ``mode="tx"`` (terminology server).
* ``invalid="semantic"`` cases without outputs that evaluate to a value, e.g.
  ``testDollarOrderNotAllowed`` and most of the ``isSemanticChecks`` group:
  they need a static type checker (see the scoring rules).
* ``parameters-example-types.xml``: ``fhir.resources`` rejects its non-v4
  ``valueUuid`` while parsing the XML.

Inputs: JSON files are loaded as plain dicts with ``parse_float=Decimal`` (the
engine navigates dicts and models alike, and decimals keep their precision);
XML files through the ``fhir.resources`` R5 models.

Known failures
--------------

* ``testDistinct29``, ``testDistinct36``: upstream expects ``{ }`` from
  ``distinct()`` / ``isDistinct()`` when items cannot be compared
  (``@2020`` and ``@2020-01-01``), but FHIRPath 3.0.0 says that equality
  returning empty means the items are distinct, which the engine follows.
* ``testPolymorphicsB``: contradicts ``testPolymorphicsC`` (same expression,
  strict vs ``lenient/polymorphics`` mode). The engine is lenient: typed choice
  names such as ``valueQuantity`` are navigable.
* ``htmlTest01``: ``text.div`` is not valid in the FHIRPath 3.0.0 grammar
  (``div`` is a keyword and must be escaped with backticks).

The engine adapter is ``suite.evaluate()``. It is the only place to change
when the public evaluation API moves.

Refreshing the data
-------------------

::

    python -m tests.conformance.update_data            # latest master
    python -m tests.conformance.update_data <commit>   # pinned commit

Then regenerate the baseline and review both diffs.
