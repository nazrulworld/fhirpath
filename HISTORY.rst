=======
History
=======

0.12.0 (unreleased)
-------------------

- Fluent API (``fhirpath.FHIRPath``):

  - Python operators build FHIRPath operators and return a ``FHIRPath``: ``==``,
    ``!=``, ``<``, ``<=``, ``>``, ``>=``, ``+``, ``-``, ``*``, ``/``, ``//`` (``div``),
    ``%`` (``mod``), ``|`` (union), unary ``-``/``+`` and ``~`` (``not()``); the methods
    ``and_()``, ``or_()``, ``xor()``, ``implies()``, ``equivalent()``,
    ``not_equivalent()`` and ``in_()`` cover the rest. ``fp.gender == "male"`` used to
    compare object identity and was always ``False``. ``FHIRPath`` objects are no
    longer hashable.
  - ``fhirpath.P_``: a chain without a resource. As an argument it is an expression
    evaluated per item (``fp.name.where(P_.use == "official")``); ``compile()`` turns
    any chain into a ``CompiledExpression`` and ``bind(resource, ...)`` runs it against
    a resource. ``to_fhirpath()`` shows a chain as FHIRPath text.
  - ``each()`` (items as ``FHIRPath`` objects, keeping the Bundle and options),
    ``scalar(default=None)``, ``first_value(default=None)``, ``evaluate(expression,
    variables)`` and ``FHIRPath(..., strict=True)`` (unknown element names raise
    ``EvaluationError``). ``dir()`` lists the element names of typed data.
  - **Changed**: a negative index counts from the end, as in Python
    (``fp.name[-1]`` is the last name; it used to be empty). ``len()`` counts the
    values ``to_list()`` returns, so primitives with only extensions are no longer
    counted (``to_nodes()`` still has them). Slices with a step raise ``ValueError``.
  - ``FHIRPath(other_fhirpath)`` copies the chain instead of treating it as a
    resource. ``copy``, ``deepcopy`` and ``pickle`` work. ``repr()`` no longer raises,
    ``fp["_x"]`` navigates, and evaluation errors name the chain that failed.

- ``fhirpath.core``: ``CompiledExpression.from_tree()`` (with ``bindings``, variables
  built into the expression) and ``fhirpath.core.unparse.unparse()``, which renders an
  expression tree as FHIRPath text.
- Documentation: the FHIRPath section and the README lead with the fluent API; each
  example program has a fluent version next to the expression-string one.
- The FHIRPath conformance suite (``tests/conformance``) is now in version control and
  runs in CI.

0.11.0 (2026-12-11)
-------------------

- Relicensed from the GNU General Public License v3 (GPL-3.0) to the Apache License 2.0
  (Apache-2.0).
- ``fhirpath.json.json_default`` no longer raises ``TypeError`` for ``Decimal("Infinity")``;
  infinite decimals are serialised as floats like ``NaN`` already was.
- PostgreSQL search backend (PostgreSQL >= 18.7, < 19; optional ``fhirpath[postgresql]``):
  ``PostgresDialect``, sync and asyncio ``PostgresEngine``/``AsyncPostgresEngine``,
  ``connectors.factory.postgresql`` (psycopg 3, ``postgresql://``) and
  ``setup``/``backfill``/``teardown`` of trigger-maintained search indexes on
  fhirbase-style tables. Covers the IPA server searches (FHIR R4); see the
  PostgreSQL section of the documentation.
- Documentation rebuilt on the Furo theme around FHIRPath and FHIR Search
  (https://nazrul.dk/fhirpath/): a new home page; installation with pip, uv, pipenv and
  from GitHub releases; a FHIRPath guide with four complete examples; PostgreSQL and
  Elasticsearch guides (contrib extensions ``unaccent``, ``pg_trgm`` and ``btree_gist``,
  table structure, index mappings) with 25 and 20 worked searches over a shared sample
  data set; a backend feature matrix and a query builder (FQL) guide. Every code sample
  is run by the tests or the documentation build; old page addresses redirect to the new
  pages. The ``docs`` extra now installs ``furo``, ``sphinx-design``,
  ``sphinx-copybutton`` and ``sphinx-reredirects`` instead of ``sphinx-rtd-theme`` and
  the unused ``sphinxcontrib-httpdomain``/``sphinxcontrib-httpexample``. The README is a
  short summary that links to the documentation.
- ``QueryBuilder.total()`` / ``Query.get_total()`` and ``fhirpath.enums.TotalMode``:
  ``_total`` (``accurate``, ``estimate``, ``none``) reaches the engines; ``Bundle.total``
  is omitted for ``_total=none``.

Fixes (FHIR search conformance; they also change Elasticsearch results)

- Token ``|code`` / ``|value`` now requires the absence of a system
  (https://hl7.org/fhir/R4/search.html#token).
- ``system|code`` on primitive ``code`` elements (e.g. ``gender``) searches the code;
  the system is implied by the binding.
- A bare id in a reference search becomes ``Type/id`` for the parameter's target
  types (``Observation?patient=123`` -> ``Patient/123``); ``_revinclude`` searches typed
  references.
- Open-ended Period conditions (no ``end``/``start``) only match resources that have
  the Period, so ``date=ge...`` no longer matches observations with another
  ``effective[x]`` type.
- Date searches on ``instant`` elements accept partial precision (``date=ge2016``).
- An OR group over choice paths skips paths a prefix cannot apply to (``ge`` on
  ``Immunization.occurrenceString``) instead of failing.
- ``_include`` also follows the release's element paths, so R4 choice references such
  as ``MedicationRequest.medicationReference`` are included.
- An unknown search modifier, or one that does not apply to the parameter's type
  (``gender:foo``, ``code:in``, ``code:not-in``, ``category:of-type``,
  ``birthdate:exact``), now raises ``ValidationError`` naming the parameter and the
  modifier instead of being ignored (https://hl7.org/fhir/R4/search.html#modifiers).

Other fixes

- ``EvaluationError`` and ``FHIRPathSyntaxError`` can be pickled and copied (a syntax
  error raised in a worker process used to fail with ``TypeError``); their ``args`` now
  hold every constructor argument (``msg, expression[, line, column]``).
- The package ships ``py.typed`` (PEP 561), so type checkers use its annotations.
- ``Query.__proxy__()`` returned ``None`` instead of a proxy of the query.

Deprecated

- ``fhirpath.search.connectors.factory.pg`` (``pg://``): use
  ``connectors.factory.postgresql`` (``postgresql://``); it will be removed in the next
  major release.
- Search modifiers outside the FHIR R4 rules that the library accepted so far:
  ``:exists``, ``:not`` on non-token parameters, ``:above``/``:below`` on string,
  date, number and quantity, ``:contains`` on token, reference and uri. They emit a
  ``DeprecationWarning`` and will be rejected in the next major release.
- ``fhirpath.thirdparty`` (``Proxy``, ``ImmutableDict`` and the ``peewee``/``werkzeug``
  modules): use ``fhirpath.utils.Proxy`` and ``types.MappingProxyType``; it emits a
  ``DeprecationWarning`` and will be removed in the next major release.
  ``fhirpath.utils.Proxy.initialize()`` now returns the proxy.
- ``fhirpath.search.types.PrimitiveDataTypes`` is a read-only ``types.MappingProxyType``
  instead of an ``ImmutableDict``: lookups and iteration are unchanged, but it is no
  longer a ``dict`` subclass and cannot be hashed or pickled.

Breaking

- The license changed from GPL-3.0 to Apache-2.0 (see above).
- ``connectors.factory.pg`` (``pg://``) runs on psycopg 3 instead of psycopg2 and needs
  ``fhirpath[postgresql]``; psycopg2 is no longer a dependency. ``raw_connection``
  yields a ``psycopg.Connection``, ``get_cursor(cursor_factory=...)`` takes a psycopg 3
  cursor class and the new ``row_factory=`` (e.g. ``psycopg.rows.dict_row``) replaces
  psycopg2 cursor classes such as ``RealDictCursor``, ``get_cursor()`` rolls back unless
  ``commit=True``, ``server_info()`` returns a ``psycopg.ConnectionInfo``, ``fetch``/
  ``count`` are the search backend's instead of no-ops, and ``create(url, klass)`` uses
  ``klass``. An exception to constitution IV (no deprecation release first), accepted
  to drop the psycopg2 dependency.
- ``Engine``, ``Query``, ``QueryBuilder``, ``QueryResult``, ``LimitClause`` and ``BaseTerm``
  no longer derive from ``abc.ABC`` (none had abstract methods), and
  ``DialectBase.compile`` takes ``(query, *args, **kwargs)``, as each dialect takes its own
  backend-specific arguments.
- Python 3.14 or newer is required; 3.14 and 3.15 are tested, 3.16 is tracked as a pre-release.

Infrastructure

- GitHub Actions is the primary CI (lint, full test matrix with the search services, docs,
  package build); Travis CI runs the test matrix as a second opinion.
- Releases are published by a GitHub workflow with PyPI trusted publishing: tag ``v<version>``,
  the packages are staged on Test PyPI and published to PyPI after a maintainer approves.
  ``make release`` is gone.
- Documentation is published to GitHub Pages (https://nazrul.dk/fhirpath/); the
  Read the Docs configuration and ``tox.ini`` were removed.
- The full code base is formatted with black and passes isort, flake8 and mypy; the
  ``lint-all`` CI job is now blocking.
- ``Pipfile`` and ``Pipfile.lock`` were removed: contributors set up a plain ``venv``
  (see ``CONTRIBUTING.rst``).


0.10.5 (2020-12-17)
-------------------

Improvement

- ``BundleWrapper`` is providing two optional methods, ``calculate_fhir_base_url`` and ``resolve_absolute_uri`` and is now also taking optional parameter ``base_url``.


Fixes
- fixes ``ElasticSearchDialect.create_term`` [Kartik Sayani]

- fixes ``EngineResult.extract_references``. [Jason Paumier]

- fixes how composite search params are parsed. [Jason Paumier]

- Issue#28 `Nested GroupTerm search returns no matches <https://github.com/nazrulworld/fhirpath/issues/28>`_

- fixes ``SearchContext.normalize_param`` for composite search params [nazrulworld]

0.10.4 (2020-11-19)
-------------------

- fixes ``FHIRAbstractModel`` comparing at ``utils`` module for BundleWrapper.

- ``fallback_callable`` helper function is available at ``utils`` module.


0.10.3 (2020-11-17)
-------------------

Improvements

- More helper functions (``get_local_timezone``, ``timestamp_utc``, ``timestamp_utc``) are created.

- ``initial_bundle_data`` method is now available in Base Elasticsearch engine class,
  meaning that it is possible construct Bundle initial data into the derived class, so more flexibility.

Bugfixes

- Default bundle initial data was constructed ``meta.lastUpdated`` value with utc now time but without timezone offset, so
  during json serialization, timezone info was missed as a result reverse construct of Bundle complains validation error.

0.10.2 (2020-11-06)
-------------------

Improvements

- ``orjson`` is no longer required. ``json_dumps`` and ``json_loads`` now dynamically supports
  orjson and simplejson.


0.10.1 (2020-11-04)
-------------------

Bugfixes

- ``Connection.raw_connection`` was wrongly wrapped by ``AsyncElasticsearchConnection/ElasticsearchConnection.from_url()`` with self, instead of ``elasticsearch.AsyncElasticsearch/elasticsearch.Elasticsearch``'s instance.


0.10.0 (2020-11-04)
-------------------

Improvements


- Introducing `AsyncElasticsearchConnection`` and ``AsyncElasticsearchEngine`` the asyncio based connection and engine for Elasticsearch. See `Using Asyncio with Elasticsearch <https://elasticsearch-py.readthedocs.io/en/7.9.1/async.html>`_

- Added ``orjson`` based json serializer for Elasticsearch by default (when connection is made from connection factory).

- Added support for `_summary=text|data|count|true|false`. [arkhn]

- Added support for `_elements` search parameter. [arkhn]


Breaking

- ``async_result`` parameter is no longer needed for SearchContext, Search and Query (included async version) as from now all
  engine contains that information (``engine_class.is_async()``).

0.9.1 (2020-10-24)
------------------

- Added supports for ``_format`` and ``_pretty`` params, now there should no complain for those, instead of simply ignored. [nazrulworld]


0.9.0 (2020-10-24)
------------------

- Handle ``:identifier`` modifier for reference search parameters [simonvadee]

- fixes `BundleWrapper`` as_json mode, now includes with ``resourceType`` value. [nazrulworld]

- ``Dict`` response option has bee added in ``fhirpath.search.fhir_search`` [nazrulworld]

- Ignore empty search params #21 [simonvadee]

- Just for performance optimization issue minimum required ``zope.interface`` version is ``5.1.2``.

0.8.1 (2020-10-05)
------------------

- Disable pydantic validation for Bundle in fhirpath.utils.BundleWrapper [simonvadee]

- Two helper functions ``json_dumps`` and ``json_loads`` are now available under utils module [nazrulworld]

- Only apply search prefix on affected types #17 [simonvadee]

0.8.0 (2020-09-25)
------------------

Improvements

- add supports for some important FHIR search parameters (``_has``, ``_include`` and ``_revinclude``) [simonvadee]

- enable search on several resource types (_type search param) [Jasopaum]

- Issue #8 `Add search support for without any params or query string if context has resource type <https://github.com/nazrulworld/fhirpath/issues/8>`_ [nazrulworld]

- Issue #9 `multiple negative not working <https://github.com/nazrulworld/fhirpath/issues/9>`_ [nazrulworld]

Breaking

- ``fhirpath.search.SearchContext.resource_name`` has been changed ``fhirpath.search.SearchContext.resource_type`` and
  now datatype is List instead of string. Please check your API. [Jasopaum]

- For case of ``Elasticsearch`` based engine, you should use custom analyzer (``fhir_reference_analyzer``) for FHIR Reference type. For details see readme.


0.7.1 (2020-08-07)
------------------

- added missing ``isodate`` package dependency.


0.7.0 (2020-08-07)
------------------

Improvements

- Issue#5: Now ``ElasticsearchEngine::get_index_name`` takes one optional parameter ``resource_type``.

- Add supports for python version 3.6.

Breaking

- Make full capability with `fhir.resources <https://pypi.org/project/fhir.resources/>`_ version ``6.x.x``,
  please have a look of revolutionary changes of ``fhir.resources``.

0.6.2 (2020-06-30)
------------------

- ``fhirspec`` and ``fhir.resources`` versions are pinned.


0.6.1 (2020-05-09)
------------------
A must update release (from ``0.6.0``)!

Bugfixes

- fix: issues, those arieses due to fix bellow issue.
- fix: ``fhirpath.storage.FHIR_RESOURCE_CLASS_STORAGE``, ``fhirpath.storage.PATH_INFO_STORAGE``, ``fhirpath.storage.SEARCH_PARAMETERS_STORAGE`` and ``fhirpath.storage.FHIR_RESOURCE_SPEC_STORAGE`` took wrong FHIR release as keys.


0.6.0 (2020-05-08)
------------------

Breaking

- Hard dependency on `fhirspec <https://pypi.org/project/fhirspec/>`_.
- Minimum python version 3.7 is required.
- Minimum required ``fhir.resources`` version is now ``5.1.0`` meaning FHIR R4 4.0.1 and STU3 3.0.2.
  Please follow changes log https://pypi.org/project/fhir.resources/5.1.0/.



0.5.1 (2020-03-18)
------------------

New features

- ``__main__`` module has been created, now possible to see version and/or initiated required FHIR versions.
  For example ``python -m "fhirpath" --version``, ``python -m "fhirpath" --init-setup`` [nazrulworld]

Improvements

- Updated fix version of elasticsearch mappings.


0.5.0 (2020-03-11)
------------------

New Features

- ``FHIRPath`` (Normative Release) support available. A dedicated class is now available ```fhirpath.FHIRPath``,
  although it is working in progress (meaning that many methods/functions are yet to do complete.)

Improvements

- Add support for important FHIR search modifier ``:contains``. See https://github.com/nazrulworld/fhirpath/issues/1

- Add support for ``:above``FHIR search modifier and `èb`` prefix. See https://github.com/nazrulworld/fhirpath/issues/2

- Add support for ``:bellow`` FHIR search modifier and ``sa`` prefix. See https://github.com/nazrulworld/fhirpath/issues/2


Bugfixes

- Upgrade to this version is recommended as it includes couples of major bug fixes.


Breaking

- The ``fhirpath.navigator`` module has been removed and introduced new module ``fhirpath.model``.
  ``fhirpath.utils.Model`` has been moved to `fhirpath.model``.


0.4.1 (2019-11-05)
------------------

Bugfixes

- ``fhirpath.search.Search.parse_query_string`` now returning ``MuliDict``(what is expected) instead of ``MultiDictProxy``.


0.4.0 (2019-10-24)
------------------

Improvements

- Now full ``select`` features are accepted, meaning that you can provide multiple path in ``select`` section. for example ``select(Patient.name, Patient.gender)``.

- FHIRPath ``count()`` and ``empty()`` functions are supported.

- Supports path navigation with index and functions inside ``select``. Example ``[index]``, ``last()``, ``first()``, ``Skip()``, ``Take()``, ``count()``.

Breakings

- ``QueryResult.first`` and ``QueryResult.single`` are no longer return FHIR Model instance instead returning ``fhirpath.engine.EngineResultRow``.

- ``QueryResult.fetchall`` returning list of ``fhirpath.engine.EngineResultRow`` instead of FHIR JSON.

- ``QueryResult`` iteration returning list of FHIR Model instance on condition (if select is `*`), other than returning list of ``fhirpath.engine.EngineResultRow``.


0.3.1 (2019-10-08)
------------------

Improvements

- Add support for search parameter expression that contains with space+as (``MedicationRequest.medication as CodeableConcept``)

Bugfixes

- ``not`` modifier is now working for ``Coding`` and ``CodeableConcept``.

- "ignore_unmapped" now always True in case of nested query.

- "unmapped_type" now set explicitly long value. See related issue https://stackoverflow.com/questions/17051709/no-mapping-found-for-field-in-order-to-sort-on-in-elasticsearch


0.3.0 (2019-09-30)
------------------

Improvements

- Supports multiple AND values for same search parameter!.

- Add support FHIR version ``STU3`` compability for Money type search.[nazrulworld]

- IN Query support added.[nazrulworld]

- Support PathElement that contains string path with .as(), thus suports for Search also.

- Supports ``Duration`` type in Search.

- Add support ``composite`` type search param.


Bugfixes

- Multiple search values (IN search)

- Missing ``text`` for HumanName and Address search.



0.2.0 (2019-09-15)
------------------

Breakings:

- Built-in providers ( ``guillotina_app`` and ``plone_app`` ) have been wiped as both becoming separate pypi project.

- ``queries`` module has been moved from ``fql`` sub-package to fhirpath package and also renamed as ``query``.


Improvements:

- There are so many improvements made for almost all most modules.

- FhirSearch coverages are increased.

- Sort, Limit facilities added in Query as well in FhirSearch.


Bugfixes:

- numbers of bugs fixed.



0.1.1 (2019-08-15)
------------------

- First working version has been released. Of-course not full featured.


0.1.0 (2018-12-15)
------------------

* First release on PyPI.(Just register purpose, not usable at all, next release coming soon)
