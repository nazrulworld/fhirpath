.. meta::
   :description: Follow references inside a Bundle and through your own resolver with FHIRPath resolve().

==================
Resolve references
==================

``resolve()`` turns a ``Reference`` into the resource it points to, so an expression can
continue into it (``subject.resolve().name``). fhirpath resolves references inside a
Bundle and to contained resources by itself; for everything else it calls a resolver you
provide.

**Input**: the sample Bundle, one Observation with a contained Practitioner and two
Observations that point outside the Bundle. **Output**: the resolved values.

Inside a Bundle
===============

References are matched against the Bundle's ``fullUrl`` values (relative references such
as ``Patient/pat-1`` against the end of the ``fullUrl``):

.. literalinclude:: ../../examples/fhirpath/references.py
   :language: python
   :start-after: # [start:bundle]
   :end-before: # [end:bundle]
   :dedent: 4

Contained resources
===================

A reference starting with ``#`` points to a resource in ``contained``:

.. literalinclude:: ../../examples/fhirpath/references.py
   :language: python
   :start-after: # [start:contained]
   :end-before: # [end:contained]
   :dedent: 4

Your own resolver
=================

Any other reference goes to ``resolver(reference, origin)``. ``reference`` is the
reference text; ``origin`` is the engine node that holds it. Return a dict or a
``fhir.resources`` model, or ``None`` when the target is unknown, which makes
``resolve()`` return nothing for that reference:

.. literalinclude:: ../../examples/fhirpath/references.py
   :language: python
   :start-after: # [start:resolver]
   :end-before: # [end:resolver]
   :dedent: 4

Output
======

.. literalinclude:: ../../examples/fhirpath/references.out
   :language: text

Errors
======

* An exception raised by your resolver is not caught: it propagates out of
  ``evaluate()``, so database errors are not mistaken for "not found".
* ``fhirpath.core.EvaluationError`` for run-time errors in the expression itself.

The whole program
=================

.. literalinclude:: ../../examples/fhirpath/references.py
   :language: python
