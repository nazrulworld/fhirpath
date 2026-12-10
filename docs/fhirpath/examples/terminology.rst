.. meta::
   :description: Back memberOf(), subsumes() and subsumedBy() with your own terminology service.

==========================
Custom terminology service
==========================

``memberOf()``, ``subsumes()`` and ``subsumedBy()`` need terminology knowledge that a
FHIRPath engine does not have. fhirpath asks an object you pass as ``terminology=``. It
implements two methods of ``fhirpath.core.Terminology`` and answers ``True``, ``False``
or ``None`` (unknown, which makes the function return an empty collection).

**Input**: the sample Bundle. **Output**: the vital-sign observations, the diabetes
conditions and three edge cases.

The service
===========

``member_of(value, valueset)`` receives a ``str`` for a ``code`` element, and the
engine's node for a Coding or CodeableConcept: ``type_name`` is its FHIR type, ``get()``
reads a primitive child, ``child()`` returns child nodes. ``subsumes(system, code_a,
code_b)`` asks whether ``code_a`` subsumes ``code_b`` in ``system``:

.. literalinclude:: ../../examples/fhirpath/terminology.py
   :language: python
   :start-after: # [start:service]
   :end-before: # [end:service]

Using it
========

A variable that must be a Coding (the argument of ``subsumedBy()``) is passed as a typed
value, here a ``fhir.resources`` ``Coding``. A plain dict has no FHIR type and is not
treated as a Coding.

.. literalinclude:: ../../examples/fhirpath/terminology.py
   :language: python
   :start-after: # [start:usage]
   :end-before: # [end:usage]
   :dedent: 4

Output
======

.. literalinclude:: ../../examples/fhirpath/terminology.out
   :language: text

Errors
======

* ``fhirpath.core.EvaluationError`` ("no terminology service configured") when one of
  the three functions is used without ``terminology=``.
* Exceptions raised by your service propagate out of ``evaluate()``.

The whole program
=================

.. literalinclude:: ../../examples/fhirpath/terminology.py
   :language: python
