.. meta::
   :description: Read language tags and translations and use FHIRPath string functions on Chinese, Japanese or accented text.

=========================
Text in several languages
=========================

FHIR records languages at three levels: ``language`` on a resource, the
`language <https://hl7.org/fhir/R4/extension-language.html>`_ extension on a single
element, and translations of a string in the
`translation <https://hl7.org/fhir/R4/extension-translation.html>`_ extension.
FHIRPath reaches all three with ``extension(url)``, and its string functions count
characters, not bytes, so they behave the same on any script.

**Input**: a synthetic Patient with a Chinese and an English name, and a Condition whose
text has Chinese and Japanese translations. **Output**: the language of each name, the
condition text in three languages and a few string functions on a Chinese address.

Language tags
=============

``extension()`` is called on the string element itself (``text``), which reads the
``_text`` part of the JSON:

.. literalinclude:: ../../examples/fhirpath/fluent_multilingual.py
   :language: python
   :start-after: # [start:language]
   :end-before: # [end:language]
   :dedent: 4

Translations with a fallback
============================

Each ``translation`` extension has a ``lang`` and a ``content`` sub-extension. The
union ``... | $this`` puts the original text after the translation, so ``first()``
returns the translation when there is one and the original text otherwise (``ko``
below):

.. literalinclude:: ../../examples/fhirpath/fluent_multilingual.py
   :language: python
   :start-after: # [start:translation]
   :end-before: # [end:translation]
   :dedent: 4

String functions
================

``length()``, ``substring()``, ``indexOf()`` and ``toChars()`` work on characters.
In ``matches()``, select a script with a character range such as
``[一-鿿]`` (CJK Unified Ideographs); Unicode property classes such as
``\p{IsHan}`` are not supported by the regular expression engine.

.. literalinclude:: ../../examples/fhirpath/fluent_multilingual.py
   :language: python
   :start-after: # [start:strings]
   :end-before: # [end:strings]
   :dedent: 4

Output
======

.. literalinclude:: ../../examples/fhirpath/fluent_multilingual.out
   :language: text

The whole program
=================

.. literalinclude:: ../../examples/fhirpath/fluent_multilingual.py
   :language: python

With expression strings
=======================

The same program as compiled expressions. The language is passed to ``evaluate()`` as
the environment variable ``%lang``. It prints the same output.

.. literalinclude:: ../../examples/fhirpath/multilingual.py
   :language: python
   :start-after: # [start:expressions]
   :end-before: # [end:expressions]

.. literalinclude:: ../../examples/fhirpath/multilingual.out
   :language: text

.. dropdown:: The whole program (expression strings)

   .. literalinclude:: ../../examples/fhirpath/multilingual.py
      :language: python
