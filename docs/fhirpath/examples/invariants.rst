.. meta::
   :description: Check FHIR invariants against many resources with the fluent FHIRPath API and report every failure.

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
Period); two are local rules. Each is built from ``P_``, a chain that is not bound to a
resource, and compiled once. Python operators (``==``, ``<=``) and the ``and_()``,
``or_()`` and ``implies()`` methods build the FHIRPath operators; ``P_`` inside
``where()`` and ``all()`` refers to each item. ``to_fhirpath()`` shows the expression a
chain builds, for example ``period.all(start.hasValue().not() or end.hasValue().not()
or start <= end)`` for ``per-1``:

.. literalinclude:: ../../examples/fhirpath/fluent_invariants.py
   :language: python
   :start-after: # [start:invariants]
   :end-before: # [end:invariants]

Checking resources
==================

``CompiledExpression.test()`` evaluates a rule as a predicate: a single Boolean is
returned as is, anything else means "is the result non-empty". The data is FHIR R4, so
each resource is first parsed into its ``fhir.resources.R4B`` model; a plain dict would
be typed as R5, where ``Encounter.period`` no longer exists (see
:ref:`fhirpath-releases`):

.. literalinclude:: ../../examples/fhirpath/fluent_invariants.py
   :language: python
   :pyobject: check

Output
======

.. literalinclude:: ../../examples/fhirpath/fluent_invariants.out
   :language: text

Errors
======

* ``fhirpath.core.FHIRPathSyntaxError`` when a string argument (``where("…")``) is not
  valid FHIRPath; it is raised while the rules are built, before any resource is
  checked.
* ``fhirpath.core.EvaluationError`` from ``test()`` when a rule fails at run time, for
  example ``<=`` on a collection with more than one item.
* ``pydantic.ValidationError`` from ``model_validate()`` when a resource does not fit the
  FHIR model.

The whole program
=================

.. literalinclude:: ../../examples/fhirpath/fluent_invariants.py
   :language: python

With expression strings
=======================

When the invariants come as text (from a StructureDefinition, a profile or a
database), compile each expression string with ``compile()``. The result is the same
``CompiledExpression`` and is checked the same way. It prints the same output.

.. literalinclude:: ../../examples/fhirpath/invariants.py
   :language: python
   :start-after: # [start:invariants]
   :end-before: # [end:invariants]

.. literalinclude:: ../../examples/fhirpath/invariants.py
   :language: python
   :pyobject: check

.. literalinclude:: ../../examples/fhirpath/invariants.out
   :language: text

.. dropdown:: The whole program (expression strings)

   .. literalinclude:: ../../examples/fhirpath/invariants.py
      :language: python
