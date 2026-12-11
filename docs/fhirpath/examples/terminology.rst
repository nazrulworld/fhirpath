.. meta::
   :description: Back memberOf(), subsumes() and subsumedBy() with your own terminology service, called from the fluent FHIRPath API.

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

Pass the service to ``FHIRPath(bundle, terminology=...)``; every chain started from it
can call the three functions, also on the items ``each()`` returns. The value set URL
is a plain string argument. The argument of ``subsumedBy()`` must be a Coding: pass a
typed value, here a ``fhir.resources`` ``Coding``; a plain dict has no FHIR type and is
not treated as a Coding.

.. literalinclude:: ../../examples/fhirpath/fluent_terminology.py
   :language: python
   :start-after: # [start:usage]
   :end-before: # [end:usage]
   :dedent: 4

Output
======

.. literalinclude:: ../../examples/fhirpath/fluent_terminology.out
   :language: text

Errors
======

* ``fhirpath.core.EvaluationError`` ("no terminology service configured") when one of
  the three functions is called on a ``FHIRPath`` created without ``terminology=``.
* Exceptions raised by your service propagate out of the call.

The whole program
=================

.. literalinclude:: ../../examples/fhirpath/fluent_terminology.py
   :language: python

With expression strings
=======================

The same checks as compiled expressions; ``test()`` and ``evaluate()`` take the same
``terminology=`` keyword, and the Coding is passed as a ``%variable``. It prints the
same output.

.. literalinclude:: ../../examples/fhirpath/terminology.py
   :language: python
   :start-after: # [start:usage]
   :end-before: # [end:usage]
   :dedent: 4

.. literalinclude:: ../../examples/fhirpath/terminology.out
   :language: text

.. dropdown:: The whole program (expression strings)

   .. literalinclude:: ../../examples/fhirpath/terminology.py
      :language: python
