.. meta::
   :description: Pull, filter and reshape values from a FHIR Bundle with FHIRPath.

==========================
Extract data from a Bundle
==========================

FHIRPath is a compact way to pull data out of FHIR documents. This program reads the
sample Bundle and prints a patient list, a table of vital signs, an average and a list of
active conditions.

**Input**: the sample Bundle, loaded with ``parse_float=Decimal`` so that decimals keep
their precision. **Output**: plain text rows.

The expressions
===============

All expressions are compiled once. ``ofType()`` picks resources from the Bundle,
``where()`` filters, ``select()`` builds new values, ``iif()`` branches on the type of a
choice element (``effective[x]``) and ``avg()`` aggregates:

.. literalinclude:: ../../examples/fhirpath/bundle_extraction.py
   :language: python
   :start-after: # [start:expressions]
   :end-before: # [end:expressions]

Building rows
=============

Complex elements come back as they are in the input (here: dicts), primitives as Python
values. Dates keep their precision: ``str()`` of ``1950-06`` is ``1950-06``.

.. literalinclude:: ../../examples/fhirpath/bundle_extraction.py
   :language: python
   :start-after: # [start:rows]
   :end-before: # [end:rows]
   :dedent: 4

Output
======

.. literalinclude:: ../../examples/fhirpath/bundle_extraction.out
   :language: text

Errors
======

* ``fhirpath.core.EvaluationError`` when an expression fails at run time, for example a
  string operation on a collection with several items. ``first()`` in ``CITY`` avoids
  that for patients with several addresses.

The whole program
=================

.. literalinclude:: ../../examples/fhirpath/bundle_extraction.py
   :language: python
