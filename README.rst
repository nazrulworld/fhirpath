========
fhirpath
========

.. image:: https://github.com/nazrulworld/fhirpath/actions/workflows/ci.yml/badge.svg?branch=main
        :target: https://github.com/nazrulworld/fhirpath/actions/workflows/ci.yml
        :alt: CI (GitHub Actions)

.. image:: https://app.travis-ci.com/nazrulworld/fhirpath.svg?branch=main
        :target: https://app.travis-ci.com/github/nazrulworld/fhirpath
        :alt: CI (Travis)

.. image:: https://github.com/nazrulworld/fhirpath/actions/workflows/docs.yml/badge.svg?branch=main
        :target: https://nazrul.dk/fhirpath/
        :alt: Documentation

.. image:: https://codecov.io/gh/nazrulworld/fhirpath/branch/main/graph/badge.svg
   :target: https://codecov.io/gh/nazrulworld/fhirpath/branch/main
   :alt: Test Coverage

.. image:: https://img.shields.io/pypi/pyversions/fhirpath.svg
   :target: https://pypi.python.org/pypi/fhirpath/
   :alt: Python Versions

.. image:: https://img.shields.io/pypi/v/fhirpath.svg
   :target: https://pypi.python.org/pypi/fhirpath

.. image:: https://img.shields.io/pypi/l/fhirpath.svg
   :target: https://pypi.python.org/pypi/fhirpath/
   :alt: License

.. image:: https://static.pepy.tech/personalized-badge/fhirpath?period=total&units=international_system&left_color=black&right_color=green&left_text=Downloads
    :target: https://pepy.tech/project/fhirpath
    :alt: Downloads

.. image:: https://www.hl7.org/fhir/assets/images/fhir-logo-www.png
        :target: https://www.hl7.org/fhir/fhirpath.html
        :alt: HL7® FHIR®

**FHIRPath evaluation and FHIR Search for Python.** fhirpath evaluates FHIRPath_
expressions (3.0.0, with the FHIR®-specific extensions) against FHIR resources, and runs
`FHIR Search <https://hl7.org/fhir/R4/search.html>`_ against resources stored in
PostgreSQL or Elasticsearch, with one API. FHIR STU3, R4, R4B and R5.

* A complete FHIRPath 3.0.0 engine with a fluent Python API: passes 1182 of the 1186
  runnable cases of the official conformance test suite. No database needed.
* FHIR Search with token, string, date, reference, number/quantity and common
  parameters, modifiers, sorting, paging, ``_include``/``_revinclude``, chaining and
  ``_has``; synchronous and asyncio engines.
* Backends: PostgreSQL 18 (``jsonb``, on your existing tables) and Elasticsearch 7.17.
* A query builder (FQL) for searches written in Python.

**Documentation: https://nazrul.dk/fhirpath/**

Installation
------------

Python 3.14 or newer. With pip (uv: ``uv add``, pipenv: ``pipenv install``)::

    python -m pip install fhirpath                                   # FHIRPath
    python -m pip install "fhirpath[postgresql]" "psycopg[binary]"   # + PostgreSQL search
    python -m pip install fhirpath "elasticsearch[async]>=7.17,<8"   # + Elasticsearch search

Wheels are also attached to each `GitHub release
<https://github.com/nazrulworld/fhirpath/releases>`_, with ``SHA256SUMS``. See
`Installation <https://nazrul.dk/fhirpath/getting-started/installation.html>`_.

FHIRPath
--------

Walk a resource with Python attribute access, methods and operators:

    >>> import datetime
    >>> from fhirpath import FHIRPath, P_
    >>> patient = {
    ...     "resourceType": "Patient",
    ...     "birthDate": "1974-12-25",
    ...     "name": [{"use": "official", "family": "Chalmers", "given": ["Peter", "James"]}],
    ... }
    >>> fp = FHIRPath(patient)
    >>> fp.name.where(P_.use == "official").given.to_list()
    ['Peter', 'James']
    >>> (fp.birthDate < datetime.date(2000, 1, 1)).to_list()
    [True]

Or evaluate an expression string, such as a FHIR invariant:

    >>> from fhirpath.core import evaluate
    >>> evaluate(patient, "name.where(use = 'official').given.first() + ' ' + name.family")
    ['Peter Chalmers']

More: the `FHIRPath guide <https://nazrul.dk/fhirpath/fhirpath/guide.html>`_ and
`complete examples <https://nazrul.dk/fhirpath/fhirpath/examples/index.html>`_
(invariants, Bundle extraction, references, terminology).

FHIR Search
-----------

On PostgreSQL, with an engine whose ``current_url()`` returns your FHIR base URL:

.. code-block:: python

    connection = create_connection(DSN)  # "postgresql://user:password@host/db"
    config = PostgresSearchConfig(schema="fhirpath_docs")  # default schema: public
    engine = Engine(FHIR_VERSION.R4, lambda engine: connection, None, config)

    bundle = fhir_search(
        SearchContext(engine, "Observation"),
        params=(("patient", "pat-1"), ("category", "vital-signs")),
        response_as_dict=True,
    )

The same call works with an Elasticsearch engine. More:
`PostgreSQL <https://nazrul.dk/fhirpath/fhir-search/postgresql/index.html>`_ (setup of
the ``unaccent``, ``pg_trgm`` and ``btree_gist`` extensions, table structure, 25 worked
searches), `Elasticsearch <https://nazrul.dk/fhirpath/fhir-search/elasticsearch/index.html>`_,
the `feature matrix <https://nazrul.dk/fhirpath/fhir-search/overview.html>`_ and the
`query builder <https://nazrul.dk/fhirpath/fhir-search/fql.html>`_.

Used by
-------

* `fhirpath-guillotina <https://pypi.org/project/fhirpath-guillotina/>`_: a
  guillotina-based FHIR provider (Elasticsearch).
* `collective.fhirpath <https://pypi.org/project/collective.fhirpath/>`_: a Plone-based
  provider (Elasticsearch).

Contributing and license
------------------------

Contributions are welcome: see `Contributing
<https://nazrul.dk/fhirpath/project/contributing.html>`_. Licensed under the Apache
License 2.0.

This package skeleton was created with `Cookiecutter
<https://github.com/audreyr/cookiecutter>`_ and the `audreyr/cookiecutter-pypackage
<https://github.com/audreyr/cookiecutter-pypackage>`_ project template.

.. _FHIRPath: https://hl7.org/fhirpath/

© Copyright HL7® logo, FHIR® logo and the flaming fire are registered trademarks
owned by `Health Level Seven International <https://www.hl7.org/legal/trademarks.cfm?ref=https://pypi.org/project/fhir-resources/>`_

**"FHIR® is the registered trademark of HL7 and is used with the permission of HL7.
Use of the FHIR trademark does not constitute endorsement of this product by HL7"**
