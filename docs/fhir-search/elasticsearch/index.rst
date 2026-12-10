.. meta::
   :description: Run FHIR Search on Elasticsearch 7.17: from an empty server to a first search.

=============
Elasticsearch
=============

fhirpath runs FHIR searches and FQL queries against FHIR resources indexed in
Elasticsearch 7.17. Your application owns the index and the documents; fhirpath
generates the mappings from the FHIR specification, compiles each search into an
Elasticsearch query and returns a FHIR ``searchset`` Bundle. The calling code is the
same as for :doc:`PostgreSQL </fhir-search/postgresql/index>`; only the engine
differs.

From an empty server to a first search
======================================

This takes about ten minutes. You need Docker (or any Elasticsearch 7.17 server) and
Python 3.14.

1. Start a throw-away server
----------------------------

.. code-block:: console

   $ docker run --rm -d --name fhirpath-es -p 9200:9200 \
       -e discovery.type=single-node -e xpack.security.enabled=false \
       -e ES_JAVA_OPTS="-Xms512m -Xmx512m" \
       docker.elastic.co/elasticsearch/elasticsearch:7.17.29

Security is switched off: use this only for a local experiment. After about 20 seconds,
``curl -s localhost:9200`` shows the version.

2. Install fhirpath and get the examples
----------------------------------------

.. tab-set::
   :sync-group: installer

   .. tab-item:: uv
      :sync: uv

      .. code-block:: console

         $ git clone https://github.com/nazrulworld/fhirpath.git && cd fhirpath
         $ uv venv && uv pip install -e . "elasticsearch[async]>=7.17,<8"

   .. tab-item:: pip
      :sync: pip

      .. code-block:: console

         $ git clone https://github.com/nazrulworld/fhirpath.git && cd fhirpath
         $ python -m venv .venv && . .venv/bin/activate
         $ python -m pip install -e . "elasticsearch[async]>=7.17,<8"

   .. tab-item:: pipenv
      :sync: pipenv

      .. code-block:: console

         $ git clone https://github.com/nazrulworld/fhirpath.git && cd fhirpath
         $ pipenv install -e . "elasticsearch[async]>=7.17,<8" && pipenv shell

The examples connect to ``http://localhost:9200``; set ``FHIRPATH_DOCS_ES_URL`` to use
another server.

3. Create the index and index the sample data
---------------------------------------------

.. code-block:: console

   $ python docs/examples/search/elasticsearch/load.py
   Elasticsearch 7.17.29; index fhirpath_docs_examples
   Indexed 15 resources of Organization, Practitioner, Patient, Encounter, Observation, Condition

``load.py`` creates the index ``fhirpath_docs_examples`` with mappings generated from
the FHIR R4 specification and indexes the :doc:`sample data </fhir-search/sample-data>`.
:doc:`setup` explains the index and the engine subclass.

4. Search
---------

.. literalinclude:: ../../examples/search/elasticsearch/first_search.py
   :language: python
   :lines: 10-

.. code-block:: console

   $ python docs/examples/search/elasticsearch/first_search.py

.. literalinclude:: ../../examples/search/elasticsearch/first_search.out
   :language: text

The same output as the :doc:`PostgreSQL first search </fhir-search/postgresql/index>`.

asyncio
=======

Use ``AsyncElasticsearchEngine`` with an ``elasticsearch.AsyncElasticsearch`` client
(``create_connection(url, "elasticsearch.AsyncElasticsearch")``); ``fhir_search`` then
returns an awaitable. :doc:`examples` runs every search both ways.

Next
====

* :doc:`setup`: the engine subclass, index settings, mappings and documents.
* :doc:`examples`: 20 worked searches with their results.
* :doc:`/fhir-search/overview`: what this backend supports compared with PostgreSQL.

.. toctree::
   :hidden:

   setup
   examples
