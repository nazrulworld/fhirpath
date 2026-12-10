.. meta::
   :description: Install fhirpath with pip, uv or pipenv, add the PostgreSQL or Elasticsearch extras, or install a wheel from a GitHub release.

============
Installation
============

fhirpath is on `PyPI <https://pypi.org/project/fhirpath/>`_. It needs **Python 3.14 or
newer**. Pick your installer once below; every tab group on this site follows your choice.

FHIRPath only
=============

The FHIRPath engine has no database dependency. This is all you need to evaluate
expressions:

.. tab-set::
   :sync-group: installer

   .. tab-item:: uv
      :sync: uv

      .. code-block:: console

         $ uv add fhirpath

      In an existing virtual environment without a uv project, use
      ``uv pip install fhirpath``.

   .. tab-item:: pip
      :sync: pip

      .. code-block:: console

         $ python -m pip install fhirpath

   .. tab-item:: pipenv
      :sync: pipenv

      .. code-block:: console

         $ pipenv install fhirpath

FHIR Search on PostgreSQL
=========================

The ``postgresql`` extra installs `psycopg 3 <https://www.psycopg.org/psycopg3/>`_ and its
connection pool. psycopg needs a build of its C layer; ``psycopg[binary]`` (prebuilt
wheels) is the simplest choice, ``psycopg[c]`` compiles against your system ``libpq``.

.. tab-set::
   :sync-group: installer

   .. tab-item:: uv
      :sync: uv

      .. code-block:: console

         $ uv add "fhirpath[postgresql]" "psycopg[binary]"

   .. tab-item:: pip
      :sync: pip

      .. code-block:: console

         $ python -m pip install "fhirpath[postgresql]" "psycopg[binary]"

   .. tab-item:: pipenv
      :sync: pipenv

      .. code-block:: console

         $ pipenv install "fhirpath[postgresql]" "psycopg[binary]"

The server must be PostgreSQL 18.7 or later, below 19.0. See
:doc:`/fhir-search/postgresql/setup`.

FHIR Search on Elasticsearch
============================

The Elasticsearch backend uses the official 7.x client (with its asyncio support). Install
it next to fhirpath:

.. tab-set::
   :sync-group: installer

   .. tab-item:: uv
      :sync: uv

      .. code-block:: console

         $ uv add fhirpath "elasticsearch[async]>=7.17,<8"

   .. tab-item:: pip
      :sync: pip

      .. code-block:: console

         $ python -m pip install fhirpath "elasticsearch[async]>=7.17,<8"

   .. tab-item:: pipenv
      :sync: pipenv

      .. code-block:: console

         $ pipenv install fhirpath "elasticsearch[async]>=7.17,<8"

The server must be Elasticsearch 7.17. See :doc:`/fhir-search/elasticsearch/setup`.

From a GitHub release
=====================

Every release is also published on the
`GitHub releases page <https://github.com/nazrulworld/fhirpath/releases>`_ with the wheel,
the source distribution and a ``SHA256SUMS`` file. Use it to pin an exact build, or where
PyPI is not reachable but GitHub is.

Download the wheel and the checksums, and verify the wheel before installing it
(replace the version with the release you want):

.. parsed-literal::

   $ VERSION=\ |release|
   $ BASE=https://github.com/nazrulworld/fhirpath/releases/download/v$VERSION
   $ curl -LO "$BASE/fhirpath-$VERSION-py3-none-any.whl" -LO "$BASE/SHA256SUMS"
   $ sha256sum --check --ignore-missing SHA256SUMS
   fhirpath-\ |release|\ -py3-none-any.whl: OK

On macOS, use ``shasum -a 256 --check --ignore-missing SHA256SUMS``. Then install the
verified file:

.. tab-set::
   :sync-group: installer

   .. tab-item:: uv
      :sync: uv

      .. parsed-literal::

         $ uv add ./fhirpath-\ |release|\ -py3-none-any.whl

   .. tab-item:: pip
      :sync: pip

      .. parsed-literal::

         $ python -m pip install ./fhirpath-\ |release|\ -py3-none-any.whl

   .. tab-item:: pipenv
      :sync: pipenv

      .. parsed-literal::

         $ pipenv install ./fhirpath-\ |release|\ -py3-none-any.whl

Add an extra the usual way, for example
``"./fhirpath-``\ |release|\ ``-py3-none-any.whl[postgresql]"``. The release tag is the
version with a ``v`` in front (``v``\ |release|).

From a clone (development)
==========================

To work on fhirpath itself, clone the repository and install it in editable mode with all
extras (tests, lint, docs and both backends):

.. tab-set::
   :sync-group: installer

   .. tab-item:: uv
      :sync: uv

      .. code-block:: console

         $ git clone https://github.com/nazrulworld/fhirpath.git
         $ cd fhirpath
         $ uv venv && uv pip install -e ".[all]"

   .. tab-item:: pip
      :sync: pip

      .. code-block:: console

         $ git clone https://github.com/nazrulworld/fhirpath.git
         $ cd fhirpath
         $ python -m venv .venv && . .venv/bin/activate
         $ python -m pip install -e ".[all]"

   .. tab-item:: pipenv
      :sync: pipenv

      .. code-block:: console

         $ git clone https://github.com/nazrulworld/fhirpath.git
         $ cd fhirpath
         $ pipenv install -e ".[all]"

See :doc:`/project/contributing` for the test and lint commands.

Supported versions
==================

.. list-table::
   :header-rows: 1
   :widths: 30 70

   * - Component
     - Supported
   * - Python
     - 3.14 and newer (tested on 3.14 and 3.15)
   * - FHIR releases
     - STU3, R4, R4B, R5
   * - FHIRPath
     - 3.0.0 (STU 3) with the FHIR-specific extensions
   * - PostgreSQL
     - 18.7 or later, below 19.0, ``UTF8`` database
   * - Elasticsearch
     - 7.17 (client ``elasticsearch[async]>=7.17,<8``)
