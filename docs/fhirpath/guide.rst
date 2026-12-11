.. meta::
   :description: Navigate FHIR resources with the fluent FHIRPath API, pass variables, resolve references, plug in terminology and handle errors.

==============
FHIRPath guide
==============


The ``fhirpath.core`` package is a complete `FHIRPath <https://hl7.org/fhirpath/>`_ 3.0.0 engine. It needs no
database: give it a resource and an expression. The recommended way to use it from
Python is the **fluent API**, ``fhirpath.FHIRPath``: you write the path as Python
attribute access and method calls. The same engine also takes whole expression strings
(:ref:`fhirpath-expression-strings`), which is useful when the expression comes from
elsewhere, such as a FHIR invariant or a SearchParameter.

Resources can be ``fhir.resources`` model instances or plain JSON dicts (load JSON with
``json.loads(text, parse_float=decimal.Decimal)`` to keep decimal precision):

.. doctest::

    >>> patient = {
    ...     "resourceType": "Patient",
    ...     "id": "example",
    ...     "active": True,
    ...     "gender": "male",
    ...     "birthDate": "1974-12-25",
    ...     "name": [
    ...         {"use": "official", "family": "Chalmers", "given": ["Peter", "James"]},
    ...         {"use": "usual", "given": ["Jim"]},
    ...     ],
    ...     "telecom": [{"system": "phone", "value": "(03) 5555 6473", "use": "work"}],
    ... }

.. _fhirpath-fluent:

Fluent API
==========

Wrap a resource in ``FHIRPath`` and walk it. Attribute access navigates elements;
calling an attribute runs the FHIRPath function of that name. ``to_list()`` returns the
result as a list (a FHIRPath collection), empty when nothing matches:

.. doctest::

    >>> from fhirpath import FHIRPath
    >>> fp = FHIRPath(patient)
    >>> fp.name.where("use = 'official'").given.to_list()
    ['Peter', 'James']
    >>> fp.name.given.count().to_list()
    [3]
    >>> fp.name.select("given.first() + ' ' + family").to_list()
    ['Peter Chalmers']
    >>> fp.name.exists("use = 'nickname'").to_list()
    [False]
    >>> fp.deceased.to_list()
    []

Every step returns a new, immutable ``FHIRPath``, so a partial path can be stored and
reused:

.. doctest::

    >>> official = fp.name.where("use = 'official'")
    >>> official.family.to_list()
    ['Chalmers']
    >>> official.given.first().to_list()
    ['Peter']

The same works with a model instance:

.. doctest::

    >>> from fhir.resources.patient import Patient
    >>> FHIRPath(Patient.model_validate(patient)).name.given.first().to_list()
    ['Peter']

Navigate elements
-----------------

Attribute access follows elements; a leading resource type name is allowed, as in
FHIRPath. An integer index picks one item and a slice picks several, as in Python
(negative positions count from the end); an index out of range gives an empty
collection instead of an error:

.. doctest::

    >>> fp.Patient.name.given.to_list()
    ['Peter', 'James', 'Jim']
    >>> fp.telecom.value.to_list()
    ['(03) 5555 6473']
    >>> fp.name[1].given.to_list()
    ['Jim']
    >>> fp.name[-1].given.to_list()
    ['Jim']
    >>> fp.name[5].given.to_list()
    []
    >>> fp.name.given[:2].to_list()
    ['Peter', 'James']

Use ``fp["…"]`` for element names that are Python keywords (``class``, ``import``, …)
or that clash with the ``FHIRPath`` API (``evaluate``, ``to_list``, …):

.. doctest::

    >>> encounter = FHIRPath({"resourceType": "Encounter", "status": "completed",
    ...                       "class": [{"coding": [{"code": "AMB"}]}]})
    >>> encounter["class"].coding.code.to_list()
    ['AMB']

Filter and test
---------------

``where()``, ``exists()``, ``all()`` and ``empty()``; ``$this`` and ``$index`` work
inside the expression argument:

.. doctest::

    >>> fp.telecom.where("system = 'phone'").value.to_list()
    ['(03) 5555 6473']
    >>> fp.name.given.where("$this.startsWith('J')").to_list()
    ['James', 'Jim']
    >>> fp.name.given.where("$index > 0").to_list()
    ['James', 'Jim']
    >>> fp.name.all("given.exists()").to_list()
    [True]
    >>> fp.deceased.empty().to_list()
    [True]
    >>> fp.name.where("given.count() > 1").use.to_list()
    ['official']

Pick items
----------

.. doctest::

    >>> fp.name.given.first().to_list()
    ['Peter']
    >>> fp.name.given.last().to_list()
    ['Jim']
    >>> fp.name.given.tail().to_list()
    ['James', 'Jim']
    >>> fp.name.given.skip(1).take(1).to_list()
    ['James']
    >>> fp.gender.single().to_list()
    ['male']

Project and reshape
-------------------

``select()`` builds new values per item, ``repeat()`` follows a path recursively and
``ofType()`` keeps items of one type (also the way to read a choice element such as
``deceased[x]``):

.. doctest::

    >>> fp.name.where("use = 'official'").select("given.first() + ' ' + family").to_list()
    ['Peter Chalmers']
    >>> fp.name.repeat("given").to_list()
    ['Peter', 'James', 'Jim']
    >>> fp.name.ofType("HumanName").count().to_list()
    [2]
    >>> fp.telecom.descendants().to_list()
    ['phone', 'work', '(03) 5555 6473']

Combine collections
-------------------

A ``FHIRPath`` or a Python list can be passed as the other collection:

.. doctest::

    >>> fp.name.given.combine(fp.name.family).to_list()
    ['Peter', 'James', 'Jim', 'Chalmers']
    >>> fp.name.given.union(["Jim", "Pete"]).to_list()
    ['Peter', 'James', 'Jim', 'Pete']
    >>> fp.name.given.intersect(["Jim", "Bob"]).to_list()
    ['Jim']
    >>> fp.name.given.exclude(["Jim"]).to_list()
    ['Peter', 'James']
    >>> fp.name.use.distinct().to_list()
    ['official', 'usual']
    >>> fp.name.given.subsetOf(fp.name.given).to_list()
    [True]

Strings
-------

.. doctest::

    >>> family = fp.name.first().family
    >>> family.upper().to_list()
    ['CHALMERS']
    >>> family.substring(0, 4).to_list()
    ['Chal']
    >>> family.startsWith("Chal").to_list()
    [True]
    >>> family.length().to_list()
    [8]
    >>> fp.name.given.join(", ").to_list()
    ['Peter, James, Jim']
    >>> fp.telecom.value.replace("(03) ", "+61 3 ").to_list()
    ['+61 3 5555 6473']
    >>> fp.telecom.value.matches("^\\(\\d+\\)").to_list()
    [True]
    >>> fp.telecom.value.split(" ").to_list()
    ['(03)', '5555', '6473']

Sort, aggregate, branch and define variables
--------------------------------------------

``sort()`` takes key expressions with an optional ``asc``/``desc``; ``aggregate()``
takes the expression and an initial value; ``iif()`` and ``coalesce()`` take
expressions; ``defineVariable()`` names a value for the rest of the chain:

.. doctest::

    >>> fp.name.given.sort().to_list()
    ['James', 'Jim', 'Peter']
    >>> fp.name.given.sort("$this desc").to_list()
    ['Peter', 'Jim', 'James']
    >>> fp.name.given.aggregate("$total + $this.length()", 0).to_list()
    [13]
    >>> fp.gender.iif("$this = 'male'", "'M'", "'F'").to_list()
    ['M']
    >>> fp.coalesce("deceased", "'alive'").to_list()
    ['alive']
    >>> fp.defineVariable("fam", "name.first().family").name.given.select(
    ...     "$this + ' ' + %fam").to_list()
    ['Peter Chalmers', 'James Chalmers', 'Jim Chalmers']

Types and keyword-named functions
---------------------------------

``is_()``, ``as_()`` and ``not_()`` stand for ``is()``, ``as()`` and ``not()``, whose
names are Python keywords:

.. doctest::

    >>> fp.gender.is_("code").to_list()
    [True]
    >>> fp.gender.as_("code").to_list()
    ['male']
    >>> fp.active.not_().to_list()
    [False]
    >>> fp.birthDate.toString().startsWith("1974").to_list()
    [True]

How arguments are read
----------------------

* Arguments of ``where``, ``select``, ``exists``, ``all``, ``repeat``, ``repeatAll``,
  ``sort``, ``iif``, ``coalesce``, the first argument of ``aggregate``, the second of
  ``trace`` and ``defineVariable``, and the type argument of ``ofType``/``is_``/``as_``
  are **FHIRPath expression strings**, evaluated per item.
* Any other argument is a **value**: ``str``, ``bool``, ``int``, ``float`` (as a
  Decimal), ``Decimal``, ``datetime.date``/``datetime``/``time`` and ``None`` become
  FHIRPath literals; a ``FHIRPath``, a list or a resource is passed as a collection.
* A chain built from ``P_`` is always an **expression**, in any position (see
  :ref:`fhirpath-unbound`). ``Expr("…")`` also marks a string as an expression:

.. doctest::

    >>> from fhirpath import P_
    >>> fp.name.where(P_.use == "official").family.to_list()
    ['Chalmers']
    >>> fp.name.given.combine(P_.name.family).to_list()
    ['Peter', 'James', 'Jim', 'Chalmers']
    >>> from fhirpath.fhirpath import Expr
    >>> fp.name.given.combine(Expr("name.family")).to_list()
    ['Peter', 'James', 'Jim', 'Chalmers']
    >>> fp.name.given.union("Jim").to_list()  # a plain str is a String value
    ['Peter', 'James', 'Jim']

Operators
---------

Python operators build FHIRPath operators and return a ``FHIRPath``, with FHIRPath
semantics (an empty operand gives an empty result):

================================================  ======================================
Python                                            FHIRPath
================================================  ======================================
``==`` ``!=`` ``<`` ``<=`` ``>`` ``>=``           ``=`` ``!=`` ``<`` ``<=`` ``>`` ``>=``
``+`` ``-`` ``*`` ``/``                           ``+`` ``-`` ``*`` ``/``
``//`` ``%``                                      ``div`` ``mod``
``|``                                             ``|`` (union)
``-x`` ``~x``                                     ``-x`` and ``x.not()``
``.and_()`` ``.or_()`` ``.xor()`` ``.implies()``  ``and`` ``or`` ``xor`` ``implies``
``.equivalent()`` ``.not_equivalent()``           ``~`` ``!~``
``.in_()``                                        ``in``
================================================  ======================================

The other operand can be a Python value, a list, another ``FHIRPath`` or a ``P_``
chain:

.. doctest::

    >>> import datetime
    >>> (fp.birthDate < datetime.date(2000, 1, 1)).to_list()
    [True]
    >>> (fp.gender == "male").to_list()
    [True]
    >>> (fp.name.given.count() + 1).to_list()
    [4]
    >>> (fp.name.first().family + ", " + fp.name.given.first()).to_list()
    ['Chalmers, Peter']
    >>> fp.active.and_(fp.name.given.count() > 2).to_list()
    [True]
    >>> fp.gender.in_(["male", "female"]).to_list()
    [True]
    >>> bool(fp.deceased == True)  # noqa: E712 - empty, so not true
    False

Because ``==`` builds an expression, ``bool(fp.gender == "male")`` and
``assert fp.gender == "male"`` work as expected; a ``FHIRPath`` is not hashable.

For anything else, call ``evaluate("…")`` on any ``FHIRPath``: the expression runs
with the current collection as its input (``$this``), and ``variables`` are
available as ``%name``:

.. doctest::

    >>> fp.evaluate("birthDate < @2000-01-01").to_list()
    [True]
    >>> fp.birthDate.evaluate("$this < @2000-01-01").to_list()
    [True]
    >>> fp.name.evaluate("where(use = %use).given", {"use": "usual"}).to_list()
    ['Jim']

Getting results
---------------

* ``to_list()``: plain Python values (see below).
* ``scalar(default=None)``: the single value, ``default`` when empty, an error when
  there are several. ``first_value(default=None)``: the first value.
* Iteration, ``len()`` and ``in``: the values, their number, membership.
* ``bool()``: predicate semantics; a single Boolean is itself, otherwise "non-empty".
* ``each()``: each item as its own ``FHIRPath``, to keep walking from it. It keeps the
  evaluation context, so ``resolve()`` still finds the other entries of a Bundle.
* ``to_nodes()``: the engine's ``Node`` objects, which carry the FHIR type, the element
  path (``node.path()``) and the parent; unlike ``to_list()`` it includes primitives
  that have only extensions.
* ``to_fhirpath()``: the chain as FHIRPath text.

.. doctest::

    >>> fp.gender.scalar()
    'male'
    >>> fp.deceased.scalar("alive")
    'alive'
    >>> fp.name.given.first_value()
    'Peter'
    >>> [given for given in fp.name.given]
    ['Peter', 'James', 'Jim']
    >>> len(fp.name.given), "Jim" in fp.name.given
    (3, True)
    >>> bool(fp.active), bool(fp.deceased), bool(fp.name.exists("use = 'nickname'"))
    (True, False, False)
    >>> [name.given.first_value() for name in fp.name.each()]
    ['Peter', 'Jim']
    >>> [node.path() for node in fp.name.given.to_nodes()]
    ['Patient.name[0].given[0]', 'Patient.name[0].given[1]', 'Patient.name[1].given[0]']
    >>> fp.name.where(P_.use == "official").given.first().to_fhirpath()
    "name.where(use = 'official').given.first()"
    >>> fp.name.first().family
    FHIRPath(['Chalmers'])

Results are plain Python values:

* FHIR primitives become FHIRPath System values: ``str``, ``bool``, ``int``, ``Decimal``,
  ``fhirpath.core.Long``, ``FPDate``/``FPDateTime``/``FPTime`` (dates and times keep their
  partial precision, ``str(value)`` gives the ISO text) and ``fhirpath.core.Quantity``.
* Complex elements (``HumanName``, a contained resource, …) are returned as they appear in
  the input: the model object, or the dict.

.. doctest::

    >>> fp.birthDate.to_list()
    [FPDate(1974-12-25)]
    >>> fp.name.first().to_list()
    [{'use': 'official', 'family': 'Chalmers', 'given': ['Peter', 'James']}]

Quantities and units (UCUM and calendar durations) are supported; ``FHIRPath(None)``
starts without a resource:

.. doctest::

    >>> FHIRPath(None).evaluate("1 'kg' = 1000 'g'").to_list()
    [True]
    >>> FHIRPath(None).evaluate("4 days + 2 'wk'").toString().to_list()
    ['18 days']


.. _fhirpath-unbound:

Reusable chains: ``P_``
=======================

``P_`` is a chain that is not bound to a resource. Use it in three ways:

* **As an argument**: inside ``where()``, ``select()``, ``all()``, ``exists()``,
  ``sort()``, … a ``P_`` chain is evaluated per item, so a condition can be written
  with Python operators instead of a string.
* **Compiled**: ``compile()`` turns any chain, bound or not, into a
  ``CompiledExpression`` that runs against many resources (``evaluate()``,
  ``test()``). Values passed as arguments (lists, other resources' collections) are
  kept in it.
* **Bound later**: ``bind(resource, variables, **options)`` runs the chain against a
  resource and returns a ``FHIRPath`` to keep walking. It takes the arguments of
  ``FHIRPath()``, and also works on a bound chain (the same steps, another resource).

.. doctest::

    >>> fp.name.select(P_.given.first() + " " + P_.family).to_list()
    ['Peter Chalmers']
    >>> rule = P_.name.where(P_.use == "official").exists().implies(P_.birthDate.exists())
    >>> rule.to_fhirpath()
    "name.where(use = 'official').exists() implies birthDate.exists()"
    >>> invariant = rule.compile()
    >>> invariant.test(patient)
    True
    >>> invariant.test({"resourceType": "Patient", "name": [{"use": "official"}]})
    False
    >>> P_.name.given.first().bind(patient).upper().to_list()
    ['PETER']
    >>> other = {"resourceType": "Patient", "name": [{"given": ["Ann"]}]}
    >>> fp.name.given.first().bind(other).to_list()
    ['Ann']

A ``P_`` chain has no value of its own: ``to_list()``, ``bool()``, iteration and
``len()`` raise ``TypeError`` until it is bound. ``FHIRPath`` objects can be copied
and pickled (a pickled bound chain stores its resource and replays the steps).

.. _fhirpath-releases:

FHIR releases and plain dicts
=============================

Type information always comes from the ``fhir.resources`` model classes. A plain dict is
typed with the package's default models, which are **FHIR R5**. Most elements are the
same in R4, but some were renamed or removed in R5 (for example ``Encounter.period`` is
``Encounter.actualPeriod`` in R5), and on a dict such an R4 element evaluates to an empty
collection. For R4 or R4B data, parse the resource into the R4B model first:

.. doctest::

    >>> from fhir.resources.R4B import get_fhir_model_class
    >>> encounter = {
    ...     "resourceType": "Encounter",
    ...     "status": "finished",
    ...     "class": {"code": "AMB"},
    ...     "period": {"start": "2024-03-01T09:00:00+01:00"},
    ... }
    >>> FHIRPath(encounter).period.start.to_list()  # typed as R5: no such element
    []
    >>> model = get_fhir_model_class("Encounter").model_validate(encounter)
    >>> FHIRPath(model).period.start.to_list()
    [FPDateTime(2024-03-01T09:00:00+01:00)]

The :doc:`invariants example <examples/invariants>` does this for every resource.

``strict=True`` makes such mistakes visible: navigating to an element the data's type
does not have raises ``EvaluationError`` instead of giving an empty collection. It
also catches typos. It applies to the steps of a bound chain, not to compiled
expressions:

.. doctest::

    >>> from fhirpath.core import EvaluationError
    >>> try:
    ...     FHIRPath(encounter, strict=True).period.start.to_list()
    ... except EvaluationError as error:
    ...     print(error.msg)
    Encounter has no element 'period'

Variables, references and other options
=======================================

Pass ``%variables`` as a dict, the second argument of ``FHIRPath()``. ``%resource``,
``%rootResource``, ``%context``, ``%ucum``, ``%sct``, ``%loinc`` and
:literal:`%\`vs-[id]\``/:literal:`%\`ext-[id]\`` are always available:

.. doctest::

    >>> FHIRPath(patient, {"use": "usual"}).name.where("use = %use").given.to_list()
    ['Jim']
    >>> FHIRPath(patient, {"minimum": 5}).evaluate("%minimum + 1").to_list()
    [6]
    >>> fp.name.first().select("%resource.id").to_list()
    ['example']

``resolve()`` finds contained resources (``#id``) and Bundle entries by itself. Anything
else (``Patient/123``, absolute URLs) goes to a ``resolver`` you provide:

.. doctest::

    >>> def resolver(reference, origin):
    ...     # return a model instance or dict, or None when unknown
    ...     return {"resourceType": "Organization", "id": "1", "name": "ACME"}
    >>> FHIRPath(
    ...     {"resourceType": "Patient", "managingOrganization": {"reference": "Organization/1"}},
    ...     resolver=resolver,
    ... ).managingOrganization.resolve().name.to_list()
    ['ACME']

``trace()`` output goes to a ``tracer`` callable, and ``now`` fixes the clock of
``now()``, ``today()`` and ``timeOfDay()`` (useful in tests):

.. doctest::

    >>> def tracer(name, values):
    ...     print(name, values)
    >>> FHIRPath(patient, tracer=tracer).name.given.trace("given").count().to_list()
    given ['Peter', 'James', 'Jim']
    [3]
    >>> from fhirpath.core import FPDateTime
    >>> fixed = FHIRPath(patient, now=FPDateTime.parse("2024-06-01T12:00:00+02:00"))
    >>> fixed.today().to_list()
    [FPDate(2024-06-01)]
    >>> fixed.evaluate("birthDate <= today() - 18 years").to_list()
    [True]

Keyword options of ``FHIRPath()`` (and of ``evaluate()`` and
``CompiledExpression.evaluate()``, see :ref:`fhirpath-expression-strings`):

* ``resolver``: ``callable(reference, origin)`` for ``resolve()``, as above.
* ``terminology``: an object implementing ``fhirpath.core.Terminology``
  (``member_of``/``subsumes``) for ``memberOf()``, ``subsumes()`` and ``subsumedBy()``.
  See the :doc:`terminology example <examples/terminology>`.
* ``tracer``: ``callable(name, values)`` receiving ``trace()`` output (default: the
  ``fhirpath.trace`` logger at DEBUG level).
* ``now``: an ``FPDateTime`` used by ``now()``/``today()``/``timeOfDay()``.
* ``strict`` (``FHIRPath()`` only): unknown element names raise an error, see
  :ref:`fhirpath-releases`.

Errors
======

Every FHIRPath error raises ``fhirpath.core.EvaluationError``; invalid syntax in an
expression argument raises its subclass ``FHIRPathSyntaxError``. A function or an
operator runs as soon as it is called, so the error comes from that call, and the
message names the chain:

.. doctest::

    >>> try:
    ...     fp.name.given + "!"  # '+' needs single items, given has 3
    ... except EvaluationError as error:
    ...     print(error)
    left operand of '+' must be a single item, got 3 (in "name.given + '!'")

Mistakes in the Python calls themselves raise ordinary Python errors: an unknown
function name raises ``AttributeError``, assigning to a ``FHIRPath`` or calling one
that is not a function raises ``TypeError``:

.. doctest::

    >>> fp.name.frobnicate()
    Traceback (most recent call last):
    ...
    AttributeError: unknown FHIRPath function 'frobnicate'

.. _fhirpath-expression-strings:

Expression strings: ``evaluate()`` and ``compile()``
====================================================

When the expression is already a string, such as a FHIR invariant, a SearchParameter
expression or a rule stored in a database, pass it to the engine as a whole.
``evaluate(resource, expression)`` returns the same list as ``to_list()``:

.. doctest::

    >>> from fhirpath.core import evaluate
    >>> evaluate(patient, "name.where(use = 'official').given")
    ['Peter', 'James']
    >>> evaluate(patient, "name.given.count()")
    [3]
    >>> evaluate(patient, "Patient.name.select(given.first() + ' ' + family)")
    ['Peter Chalmers']
    >>> evaluate(patient, "birthDate < @2000-01-01")
    [True]
    >>> evaluate(patient, "name.exists(use = 'nickname')")
    [False]
    >>> evaluate(patient, "deceased")
    []
    >>> evaluate(Patient.model_validate(patient), "name.given.first()")
    ['Peter']
    >>> evaluate(None, "1 'kg' = 1000 'g'")
    [True]

Variables and the keyword options are the same as for ``FHIRPath()``. ``nodes=True``
returns the engine's ``Node`` objects instead of plain values, like ``to_nodes()``:

.. doctest::

    >>> evaluate(patient, "%minimum + 1", {"minimum": 5})
    [6]
    >>> evaluate(
    ...     {"resourceType": "Patient", "managingOrganization": {"reference": "Organization/1"}},
    ...     "managingOrganization.resolve().name",
    ...     resolver=resolver,
    ... )
    ['ACME']

``compile()`` parses the expression once for many evaluations. ``test()`` evaluates it
as a predicate (an invariant): a single Boolean is returned as is, otherwise "is the
result non-empty", the same rule as ``bool()`` on a ``FHIRPath``:

.. doctest::

    >>> from fhirpath.core import compile
    >>> invariant = compile("name.where(use = 'official').exists() implies birthDate.exists()")
    >>> invariant.test(patient)
    True
    >>> invariant.evaluate(patient)
    [True]

Errors are the same ``EvaluationError``:

.. doctest::

    >>> try:
    ...     evaluate(patient, "name.given + ' x'")  # '+' needs single items, given has 3
    ... except EvaluationError as error:
    ...     print(error.msg)
    left operand of '+' must be a single item, got 3

Next steps
==========

* :doc:`examples/index`: complete programs for invariants, Bundle extraction, references
  and terminology, each in the fluent API and with expression strings.
* :doc:`spec-notes`: what the engine implements from the specification.
* :doc:`/api/index`: the API reference.
