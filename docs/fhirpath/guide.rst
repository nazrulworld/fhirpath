.. meta::
   :description: Evaluate and compile FHIRPath expressions, pass variables, resolve references, plug in terminology and handle errors.

==============
FHIRPath guide
==============


The ``fhirpath.core`` package is a complete `FHIRPath <https://hl7.org/fhirpath/>`_ 3.0.0 engine. It needs no
database: give it a resource and an expression.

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

Evaluate an expression
======================

``evaluate(resource, expression)`` always returns a list (a FHIRPath collection):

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

The same works with a model instance:

.. doctest::

    >>> from fhir.resources.patient import Patient
    >>> evaluate(Patient.model_validate(patient), "name.given.first()")
    ['Peter']

Results are plain Python values:

* FHIR primitives become FHIRPath System values: ``str``, ``bool``, ``int``, ``Decimal``,
  ``fhirpath.core.Long``, ``FPDate``/``FPDateTime``/``FPTime`` (dates and times keep their
  partial precision, ``str(value)`` gives the ISO text) and ``fhirpath.core.Quantity``.
* Complex elements (``HumanName``, a contained resource, …) are returned as they appear in
  the input: the model object, or the dict.

Quantities and units (UCUM and calendar durations) are supported:

.. doctest::

    >>> evaluate(None, "1 'kg' = 1000 'g'")
    [True]
    >>> evaluate(None, "(4 days + 2 'wk').toString()")
    ['18 days']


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
    >>> evaluate(encounter, "period.start")  # typed as R5: no such element
    []
    >>> model = get_fhir_model_class("Encounter").model_validate(encounter)
    >>> evaluate(model, "period.start")
    [FPDateTime(2024-03-01T09:00:00+01:00)]

The :doc:`invariants example <examples/invariants>` does this for every resource.

Compile once, evaluate many times
=================================

``compile()`` parses the expression once. ``test()`` evaluates it as a predicate
(an invariant): a single Boolean is returned as is, otherwise "is the result non-empty":

.. doctest::

    >>> from fhirpath.core import compile
    >>> invariant = compile("name.where(use = 'official').exists() implies birthDate.exists()")
    >>> invariant.test(patient)
    True
    >>> invariant.evaluate(patient)
    [True]

Variables, references and other options
=======================================

Pass ``%variables`` as a dict. ``%resource``, ``%rootResource``, ``%context``, ``%ucum``,
``%sct``, ``%loinc`` and :literal:`%\`vs-[id]\``/:literal:`%\`ext-[id]\`` are always available:

.. doctest::

    >>> evaluate(patient, "%minimum + 1", {"minimum": 5})
    [6]
    >>> evaluate(patient, "%resource.id")
    ['example']

``resolve()`` finds contained resources (``#id``) and Bundle entries by itself. Anything
else (``Patient/123``, absolute URLs) goes to a ``resolver`` you provide:

.. doctest::

    >>> def resolver(reference, origin):
    ...     # return a model instance or dict, or None when unknown
    ...     return {"resourceType": "Organization", "id": "1", "name": "ACME"}
    >>> evaluate(
    ...     {"resourceType": "Patient", "managingOrganization": {"reference": "Organization/1"}},
    ...     "managingOrganization.resolve().name",
    ...     resolver=resolver,
    ... )
    ['ACME']

Other keyword options of ``evaluate()``, ``CompiledExpression.evaluate()`` and ``FHIRPath()``:

* ``terminology``: an object implementing ``fhirpath.core.Terminology``
  (``member_of``/``subsumes``) for ``memberOf()``, ``subsumes()`` and ``subsumedBy()``.
* ``tracer``: ``callable(name, values)`` receiving ``trace()`` output (default: the
  ``fhirpath.trace`` logger at DEBUG level).
* ``now``: an ``FPDateTime`` used by ``now()``/``today()``/``timeOfDay()`` (useful in tests).
* ``nodes=True`` (``evaluate()`` only): return the engine's ``Node`` objects, which carry the
  FHIR type, element path (``node.path()``) and parent, instead of plain values.

Errors
======

Every FHIRPath error raises ``fhirpath.core.EvaluationError``. Invalid syntax raises its
subclass ``FHIRPathSyntaxError``:

.. doctest::

    >>> from fhirpath.core import EvaluationError
    >>> try:
    ...     evaluate(patient, "name.given + ' x'")  # '+' needs single items, given has 3
    ... except EvaluationError as error:
    ...     print(error.msg)
    left operand of '+' must be a single item, got 3

Fluent API
==========

``fhirpath.FHIRPath`` wraps the same engine in a chainable Python API. Attribute access
navigates elements and calling an attribute invokes the FHIRPath function of that name:

.. doctest::

    >>> from fhirpath import FHIRPath
    >>> fp = FHIRPath(patient)
    >>> fp.name.where("use = 'official'").given.to_list()
    ['Peter', 'James']
    >>> fp.name.first().family.upper().to_list()
    ['CHALMERS']
    >>> fp.name[1].given.to_list()
    ['Jim']
    >>> bool(fp.active)
    True

Arguments of ``where``, ``select``, ``exists``, ``all``, ``repeat``, ``sort``, ``iif``,
``coalesce``, ``aggregate`` and the type argument of ``ofType``/``is_``/``as_`` are
FHIRPath expression strings. Any other argument is a value: a Python value becomes a
literal, a ``FHIRPath`` or list is passed as a collection, and ``Expr("…")`` marks an
expression explicitly:

.. doctest::

    >>> from fhirpath.fhirpath import Expr
    >>> fp.name.given.combine(Expr("name.family")).to_list()
    ['Peter', 'James', 'Jim', 'Chalmers']
    >>> fp.gender.is_("code").to_list()
    [True]

* ``is_()``, ``as_()`` and ``not_()`` stand for the keyword-named functions; use
  ``fp["class"]`` for element names that are Python keywords.
* ``fp.evaluate("…")`` evaluates an expression with the current collection as input.
* Results: ``to_list()``, iteration, ``len()``, ``bool()``; ``to_nodes()`` for ``Node`` objects.

Next steps
==========

* :doc:`examples/index`: complete programs for invariants, Bundle extraction, references
  and terminology.
* :doc:`spec-notes`: what the engine implements from the specification.
* :doc:`/api/index`: the API reference.
