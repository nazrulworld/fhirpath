.. meta::
   :description: Pull, filter and reshape values from a FHIR Bundle with the fluent FHIRPath API.

==========================
Extract data from a Bundle
==========================

FHIRPath is a compact way to pull data out of FHIR documents. This program reads the
sample Bundle and prints a patient list, a table of vital signs, an average and a list of
active conditions.

**Input**: the sample Bundle, loaded with ``parse_float=Decimal`` so that decimals keep
their precision. **Output**: plain text rows.

Patients
========

``FHIRPath(bundle)`` wraps the Bundle. ``ofType()`` picks resources from it, ``where()``
filters and ``select()`` builds new values. Iterating a ``FHIRPath`` gives plain values;
``each()`` gives each resource as its own ``FHIRPath`` instead, to keep walking from it.
``first_value()`` takes the first plain value out (``None``, or the default you pass,
when there is none):

.. literalinclude:: ../../examples/fhirpath/fluent_bundle_extraction.py
   :language: python
   :start-after: # [start:patients]
   :end-before: # [end:patients]
   :dedent: 4

Dates keep their precision: ``str()`` of ``1950-06`` is ``1950-06``. ``deceased`` is a
choice element (``deceased[x]``); ``ofType("dateTime")`` keeps only the date form, and
``bool()`` on the result means "non-empty".

Vital signs
===========

``iif()`` branches on the type of another choice element (``effective[x]``):

.. literalinclude:: ../../examples/fhirpath/fluent_bundle_extraction.py
   :language: python
   :start-after: # [start:vital-signs]
   :end-before: # [end:vital-signs]
   :dedent: 4

Aggregates over the whole Bundle
================================

A chain can run over every resource at once; ``avg()`` aggregates:

.. literalinclude:: ../../examples/fhirpath/fluent_bundle_extraction.py
   :language: python
   :start-after: # [start:aggregates]
   :end-before: # [end:aggregates]
   :dedent: 4

Output
======

.. literalinclude:: ../../examples/fhirpath/fluent_bundle_extraction.out
   :language: text

Errors
======

* ``fhirpath.core.EvaluationError`` when a function fails, for example a string
  operation on a collection with several items. ``first_value()`` on ``address.city``
  copes with patients that have several addresses; ``scalar()`` would raise for them.

The whole program
=================

.. literalinclude:: ../../examples/fhirpath/fluent_bundle_extraction.py
   :language: python

With expression strings
=======================

The same program with each expression compiled once from a string and evaluated per
resource. It prints the same output.

.. literalinclude:: ../../examples/fhirpath/bundle_extraction.py
   :language: python
   :start-after: # [start:expressions]
   :end-before: # [end:expressions]

Complex elements come back as they are in the input (here: dicts), primitives as Python
values:

.. literalinclude:: ../../examples/fhirpath/bundle_extraction.py
   :language: python
   :start-after: # [start:rows]
   :end-before: # [end:rows]
   :dedent: 4

.. literalinclude:: ../../examples/fhirpath/bundle_extraction.out
   :language: text

.. dropdown:: The whole program (expression strings)

   .. literalinclude:: ../../examples/fhirpath/bundle_extraction.py
      :language: python
