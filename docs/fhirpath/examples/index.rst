.. meta::
   :description: Complete, runnable FHIRPath programs that solve realistic tasks end to end.

=================
FHIRPath examples
=================

Each example is one complete program. The code and the output on these pages are the
files the project's tests run, so they match the current release. Most read the
:doc:`sample data </fhir-search/sample-data>` (FHIR R4); all need only ``fhirpath``
installed.

Each page shows the program written with the :ref:`fluent API <fhirpath-fluent>` first.
The same program written with expression strings (``compile()``/``evaluate()``) follows
lower on the page; both print the same output.

To run one, clone the repository (or copy the script and ``docs/examples/data``) and run
it with Python::

   $ python docs/examples/fhirpath/fluent_invariants.py

.. grid:: 1 1 2 2
   :gutter: 3

   .. grid-item-card:: Validate resources with invariants
      :link: invariants
      :link-type: doc

      Check FHIR invariants against many resources and report failures.

   .. grid-item-card:: Extract data from a Bundle
      :link: bundle-extraction
      :link-type: doc

      Rows, filters, an aggregate and string building over a whole Bundle.

   .. grid-item-card:: Resolve references
      :link: references
      :link-type: doc

      ``resolve()`` in a Bundle, in contained resources and through your own resolver.

   .. grid-item-card:: Custom terminology service
      :link: terminology
      :link-type: doc

      ``memberOf()``, ``subsumes()`` and ``subsumedBy()`` backed by your terminology.

   .. grid-item-card:: Text in several languages
      :link: multilingual
      :link-type: doc

      Language tags, translations with a fallback, and string functions on any script.

.. toctree::
   :hidden:

   invariants
   bundle-extraction
   references
   terminology
   multilingual
