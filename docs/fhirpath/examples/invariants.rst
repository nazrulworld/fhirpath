.. meta::
   :description: Compile FHIRPath invariants once, test them against many resources and report every failure.

==================================
Validate resources with invariants
==================================

FHIR defines its constraints (invariants) as FHIRPath expressions that must be true.
This program checks four of them against every resource of the sample data and three
resources that break a rule, and prints a failure report.

**Input**: the sample Bundle (15 resources) and three broken resources defined in the
script. **Output**: one line per failed invariant, sorted.

The invariants
==============

Two come from the FHIR R4 core specification (``obs-6`` on Observation, ``per-1`` on
Period); two are local rules. Each expression is compiled once:

.. literalinclude:: ../../examples/fhirpath/invariants.py
   :language: python
   :start-after: # [start:invariants]
   :end-before: # [end:invariants]

Checking resources
==================

``CompiledExpression.test()`` evaluates an expression as a predicate: a single Boolean is
returned as is, anything else means "is the result non-empty". The data is FHIR R4, so
each resource is first parsed into its ``fhir.resources.R4B`` model; a plain dict would be
typed as R5, where ``Encounter.period`` no longer exists (see
:ref:`fhirpath-releases`):

.. literalinclude:: ../../examples/fhirpath/invariants.py
   :language: python
   :pyobject: check

Output
======

.. literalinclude:: ../../examples/fhirpath/invariants.out
   :language: text

Errors
======

* ``fhirpath.core.FHIRPathSyntaxError`` from ``compile()`` when an expression is not valid
  FHIRPath. Compiling at start-up surfaces it before any resource is checked.
* ``fhirpath.core.EvaluationError`` from ``test()`` when an expression fails at run time,
  for example ``+`` on a collection with more than one item.
* ``pydantic.ValidationError`` from ``model_validate()`` when a resource does not fit the
  FHIR model.

The whole program
=================

.. literalinclude:: ../../examples/fhirpath/invariants.py
   :language: python
