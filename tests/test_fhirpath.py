#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Fluent API: fhirpath.FHIRPath over the core engine."""

import datetime
from decimal import Decimal

import pytest

from fhirpath import FHIRPath
from fhirpath.core import EvaluationError, FHIRPathSyntaxError, FPDate, Quantity
from fhirpath.fhirpath import P_, Expr
from tests.core._fixtures import load_json, load_model

__author__ = "Md Nazrul Islam <email2nazrul@gmail.com>"


@pytest.fixture(params=["model", "dict"])
def fp(request):
    loader = load_model if request.param == "model" else load_json
    return FHIRPath(loader("Patient.json"))


def test_navigation(fp):
    assert fp.name.given.to_list() == ["Elector", "Patient", "Sir", "Jonson"]
    assert fp.Patient.name.family.to_list() == ["Saint", "Herbar"]
    assert fp.DomainResource.gender.to_list() == ["male"]
    assert fp["gender"].to_list() == ["male"]
    assert fp.name[1].family.to_list() == ["Herbar"]
    assert fp.name[5].to_list() == []
    assert fp.name[-1].family.to_list() == ["Herbar"]  # Python semantics
    assert fp.name[-2].family.to_list() == ["Saint"]
    assert fp.name[-3].to_list() == []
    assert fp.name.given[1:3].to_list() == ["Patient", "Sir"]
    assert fp.nonExisting.to_list() == []
    assert fp.birthDate.to_list() == [FPDate.parse("1995-12-25")]


def test_functions_and_chaining(fp):
    assert fp.name.where("use = 'official'").given.first().to_list() == ["Sir"]
    assert fp.name.given.count().to_list() == [4]
    assert fp.name.select("given.first() + ' ' + family").to_list() == [
        "Elector Saint",
        "Sir Herbar",
    ]
    assert fp.name.exists("use = 'nickname'").to_list() == [False]
    assert fp.name.all("given.exists()").to_list() == [True]
    assert fp.name.sort("family desc").family.to_list() == ["Saint", "Herbar"]
    assert fp.name.ofType("HumanName").count().to_list() == [2]
    assert fp.iif("active", "'yes'", "'no'").to_list() == ["yes"]
    assert fp.name.aggregate("$total + given.count()", 0).to_list() == [4]


def test_keyword_functions(fp):
    assert fp.gender.is_("code").to_list() == [True]
    assert fp.gender.as_("string").to_list() == []
    assert fp.active.not_().to_list() == [False]


def test_value_arguments(fp):
    given = fp.name.first().given.first()
    assert given.substring(1, 2).to_list() == ["le"]
    assert given.startsWith("Ele").to_list() == [True]
    assert given.replace("E", "e").to_list() == ["elector"]
    assert fp.birthDate.toString().startsWith("1995").to_list() == [True]
    # a Python string is a String value, an Expr is an expression
    assert fp.name.given.combine("x").count().to_list() == [5]
    assert fp.name.given.combine(Expr("name.family")).to_list()[-2:] == [
        "Saint",
        "Herbar",
    ]
    # another FHIRPath and Python lists are passed as collections
    assert fp.name.given.intersect(fp.name.first().given).to_list() == [
        "Elector",
        "Patient",
    ]
    assert fp.name.given.exclude(["Sir", "Jonson"]).to_list() == ["Elector", "Patient"]
    assert FHIRPath(None).iif(True, "1", "2").to_list() == [1]


@pytest.mark.parametrize(
    "value,expected",
    [
        (1.5, Decimal("1.5")),
        (Decimal("1.50"), Decimal("1.50")),
        (datetime.date(2020, 1, 2), FPDate.parse("2020-01-02")),
        (Quantity(5, "mg"), Quantity(5, "mg")),
        (None, None),
    ],
)
def test_python_literals(value, expected):
    combined = FHIRPath(None).combine(value).to_list()
    assert combined == ([] if expected is None else [expected])


def test_define_variable_chain(fp):
    assert fp.defineVariable("g", "gender").name.select("%g").to_list() == [
        "male",
        "male",
    ]
    with pytest.raises(EvaluationError):
        fp.defineVariable("g", "gender").defineVariable("g")


def test_variables_and_options():
    patient = {
        "resourceType": "Patient",
        "managingOrganization": {"reference": "Organization/1"},
    }
    org = {"resourceType": "Organization", "id": "1", "name": "ACME"}
    fp = FHIRPath(patient, {"limit": 2}, resolver=lambda ref, origin: org)
    assert fp.evaluate("%limit + 1").to_list() == [3]
    assert fp.managingOrganization.resolve().name.to_list() == ["ACME"]


def test_evaluate_uses_the_collection_as_input(fp):
    assert fp.name.evaluate("where(use = 'usual').text").to_list() == ["Patient Saint"]
    assert fp.name.evaluate("$this.count()").to_list() == [2]


def test_output_protocols(fp):
    assert list(fp.name.given) == fp.name.given.to_list()
    assert len(fp.name) == 2
    assert bool(fp.active) is True
    assert bool(fp.name.exists("use = 'nickname'")) is False
    assert bool(fp.name) is True
    assert bool(fp.deceased) is False
    assert repr(fp.gender) == "FHIRPath(['male'])"
    nodes = fp.name.to_nodes()
    assert [node.type_name for node in nodes] == ["HumanName", "HumanName"]
    assert fp.name.type().name.to_list() == ["HumanName", "HumanName"]


def test_immutability_and_errors(fp):
    with pytest.raises(TypeError):
        fp.name = "x"
    with pytest.raises(TypeError):
        fp()
    with pytest.raises(AttributeError):
        fp.name.noSuchFunction()
    with pytest.raises(FHIRPathSyntaxError):
        fp.name.where("use = ")
    with pytest.raises(TypeError):
        fp.name.sort(1)
    with pytest.raises(EvaluationError):
        fp.name.given.substring(1)  # more than one input item
    with pytest.raises(AttributeError):
        fp._private


def test_dir_lists_functions(fp):
    names = dir(fp)
    assert "where" in names and "is_" in names and "to_list" in names


# --- operators, unbound chains, compile/bind, output helpers -------------------

PATIENT = {
    "resourceType": "Patient",
    "id": "example",
    "active": True,
    "gender": "male",
    "birthDate": "1974-12-25",
    "name": [
        {"use": "official", "family": "Chalmers", "given": ["Peter", "James"]},
        {"use": "usual", "given": ["Jim"]},
    ],
    "telecom": [{"system": "phone", "value": "(03) 5555 6473", "use": "work"}],
}
OTHER = {
    "resourceType": "Patient",
    "id": "other",
    "active": False,
    "gender": "female",
    "birthDate": "2001-02-03",
    "name": [{"use": "official", "family": "Doe", "given": ["Jane"]}],
}


@pytest.fixture
def pt():
    return FHIRPath(PATIENT)


def test_comparison_operators(pt):
    assert (pt.gender == "male").to_list() == [True]
    assert (pt.gender != "male").to_list() == [False]
    assert (pt.gender == pt.gender).to_list() == [True]
    assert (pt.birthDate < datetime.date(2000, 1, 1)).to_list() == [True]
    assert (pt.birthDate >= FPDate.parse("1974-12-25")).to_list() == [True]
    assert (pt.name.given.count() > 2).to_list() == [True]
    assert (5 < pt.name.given.count()).to_list() == [False]  # reflected
    assert (pt.deceased == True).to_list() == []  # noqa: E712 - empty propagates
    assert bool(pt.gender == "male") is True
    with pytest.raises(TypeError):
        hash(pt)


def test_arithmetic_and_string_operators(pt):
    count = pt.name.given.count()
    assert (count + 1).to_list() == [4]
    assert (1 + count).to_list() == [4]
    assert (10 - count).to_list() == [7]
    assert (count * 2).to_list() == [6]
    assert (count / 2).to_list() == [Decimal("1.5")]
    assert (count // 2).to_list() == [1]
    assert (count % 2).to_list() == [1]
    assert (-count).to_list() == [-3]
    assert (pt.name.first().family + "!").to_list() == ["Chalmers!"]
    assert (pt.name.given | ["Jim", "Bob"]).to_list() == [
        "Peter",
        "James",
        "Jim",
        "Bob",
    ]
    assert (~pt.active).to_list() == [False]


def test_logical_methods(pt):
    assert pt.active.and_(pt.gender == "male").to_list() == [True]
    assert pt.active.or_(False).to_list() == [True]
    assert pt.active.xor(True).to_list() == [False]
    assert pt.active.implies(pt.birthDate.exists()).to_list() == [True]
    assert pt.gender.equivalent("MALE").to_list() == [True]
    assert pt.gender.not_equivalent("MALE").to_list() == [False]
    assert pt.gender.in_(["male", "female"]).to_list() == [True]


def test_operator_errors_name_the_chain(pt):
    with pytest.raises(EvaluationError) as info:
        pt.name.given + "x"
    assert "name.given + 'x'" in str(info.value)
    with pytest.raises(EvaluationError) as info:
        pt.name.given.single()
    assert info.value.expression


def test_unbound_chains_as_arguments(pt):
    assert pt.name.where(P_.use == "official").family.to_list() == ["Chalmers"]
    assert pt.name.select(P_.given.first()).to_list() == ["Peter", "Jim"]
    assert pt.name.given.combine(P_.name.family).to_list()[-1] == "Chalmers"
    assert pt.name.sort(P_.given.first()).select("given.first()").to_list() == [
        "Jim",
        "Peter",
    ]
    assert pt.name.exists(P_.use == "nickname").to_list() == [False]


def test_unbound_has_no_value():
    rule = P_.name.given.count()
    for use in (rule.to_list, rule.to_nodes, rule.scalar, lambda: list(rule)):
        with pytest.raises(TypeError, match="unbound"):
            use()
    with pytest.raises(TypeError, match="unbound"):
        bool(rule)
    with pytest.raises(TypeError, match="unbound"):
        len(rule)  # noqa: B018
    assert repr(rule) == "<unbound FHIRPath: name.given.count()>"


CHAINS = [
    lambda r: r.name.given,
    lambda r: r.Patient.name.family,
    lambda r: r.name.where("use = 'official'").given.first(),
    lambda r: r.name.where(P_.use == "official").select("given.first() + ' ' + family"),
    lambda r: r.name.given.count() > 1,
    lambda r: (r.birthDate < datetime.date(2000, 1, 1)).not_(),
    lambda r: r.name[0].given,
    lambda r: r.name[-1].given,
    lambda r: r.name.given[-2],
    lambda r: r.name.given[1:],
    lambda r: r.name.given[:-1],
    lambda r: r.name.given[-2:],
    lambda r: r.name.given[-5:1],
    lambda r: r.name.evaluate("given.count()"),
    lambda r: r.evaluate("%x + name.count()", {"x": 10}),
    lambda r: r.name.given.union(["Zed"]),
    lambda r: r.defineVariable("g", "gender").name.select("%g"),
    lambda r: r.name.given.sort("$this desc").first(),
    lambda r: r.active.implies(r.name.exists()),
    lambda r: r.name.given.combine(r.name.family),
    lambda r: r[:],
    lambda r: r,
]


@pytest.mark.parametrize("chain", CHAINS)
def test_bound_compiled_and_rebound_agree(chain):
    for resource in (PATIENT, OTHER):
        bound = chain(FHIRPath(resource))
        assert chain(P_).compile().evaluate(resource) == bound.to_list()
        assert chain(P_).bind(resource).to_list() == bound.to_list()
        assert bound.compile().evaluate(resource) == bound.to_list()
        assert chain(FHIRPath(OTHER)).bind(resource).to_list() == bound.to_list()


def test_to_fhirpath(pt):
    assert pt.to_fhirpath() == "$this"
    assert pt.name.where("use = 'official'").given.first().to_fhirpath() == (
        "name.where(use = 'official').given.first()"
    )
    assert (pt.birthDate < datetime.date(2000, 1, 1)).to_fhirpath() == (
        "birthDate < @2000-01-01"
    )
    assert ((pt.name.count() + 1) * 2).to_fhirpath() == "(name.count() + 1) * 2"
    assert (pt.gender == "male").not_().to_fhirpath() == "(gender = 'male').not()"
    assert pt.name[1].given.to_fhirpath() == "name[1].given"
    assert pt.name[-1].to_fhirpath() == "name.last()"
    assert pt["class"].to_fhirpath() == "class"
    assert pt["div"].to_fhirpath() == "`div`"
    assert P_.name.sort("family desc", "given").to_fhirpath() == (
        "name.sort(family desc, given)"
    )


def test_compile_keeps_value_arguments():
    rule = P_.name.given.intersect(["Jim", "Jane"]).compile()
    assert rule.evaluate(PATIENT) == ["Jim"]
    assert rule.evaluate(OTHER) == ["Jane"]
    assert rule.test(PATIENT) is True
    invariant = (P_.name.where(P_.use == "official").exists()).implies(
        P_.birthDate.exists()
    )
    assert invariant.compile().test(PATIENT) is True
    assert (
        invariant.compile().test(
            {"resourceType": "Patient", "name": [{"use": "official"}]}
        )
        is False
    )


def test_bind_with_options():
    org = {"resourceType": "Organization", "id": "1", "name": "ACME"}
    rule = P_.managingOrganization.resolve().name
    patient = {
        "resourceType": "Patient",
        "managingOrganization": {"reference": "Organization/1"},
    }
    assert rule.bind(patient, resolver=lambda ref, origin: org).to_list() == ["ACME"]
    assert P_.evaluate("%n * 2").bind(None, {"n": 21}).to_list() == [42]


def test_each_scalar_first_value(pt):
    names = list(pt.name.each())
    assert [n.given.first().scalar() for n in names] == ["Peter", "Jim"]
    assert all(isinstance(n, FHIRPath) for n in names)
    assert pt.gender.scalar() == "male"
    assert pt.deceased.scalar() is None
    assert pt.deceased.scalar("alive") == "alive"
    with pytest.raises(EvaluationError):
        pt.name.given.scalar()
    assert pt.name.given.first_value() == "Peter"
    assert pt.deceased.first_value(0) == 0


def test_each_keeps_bundle_context():
    bundle = {
        "resourceType": "Bundle",
        "type": "collection",
        "entry": [
            {
                "fullUrl": "http://x/Patient/1",
                "resource": {
                    "resourceType": "Patient",
                    "id": "1",
                    "name": [{"family": "A"}],
                },
            },
            {
                "fullUrl": "http://x/Observation/2",
                "resource": {
                    "resourceType": "Observation",
                    "id": "2",
                    "status": "final",
                    "code": {"text": "c"},
                    "subject": {"reference": "Patient/1"},
                },
            },
        ],
    }
    for obs in FHIRPath(bundle).entry.resource.ofType("Observation").each():
        assert obs.subject.resolve().name.family.to_list() == ["A"]


def test_evaluate_with_variables(pt):
    assert pt.name.evaluate("where(use = %u).given", {"u": "usual"}).to_list() == [
        "Jim"
    ]
    # scoped to the expression
    with pytest.raises(EvaluationError):
        pt.name.evaluate("given", {"u": 1}).evaluate("%u")


def test_len_matches_to_list():
    patient = {
        "resourceType": "Patient",
        "_gender": {"extension": [{"url": "x", "valueString": "y"}]},
    }
    gender = FHIRPath(patient).gender
    assert len(gender) == len(gender.to_list()) == 0
    assert len(gender.to_nodes()) == 1


def test_copy_from_fhirpath(pt):
    copy_ = FHIRPath(pt.name)
    assert copy_.given.to_list() == pt.name.given.to_list()
    with pytest.raises(TypeError):
        FHIRPath(pt, {"x": 1})
    with pytest.raises(TypeError):
        FHIRPath(P_.name)


def test_copy_and_pickle(pt):
    import copy
    import pickle

    chain = pt.name.where("use = 'official'").given
    assert copy.copy(chain) is chain
    assert copy.deepcopy(chain) is chain
    restored = pickle.loads(pickle.dumps(chain))
    assert restored.to_list() == chain.to_list()
    rule = pickle.loads(pickle.dumps(P_.name.given.union(["Z"])))
    assert rule.bind(PATIENT).to_list() == ["Peter", "James", "Jim", "Z"]
    compiled = pickle.loads(pickle.dumps(P_.name.given.union(["Z"]).compile()))
    assert compiled.evaluate(OTHER) == ["Jane", "Z"]


def test_item_access_edge_cases(pt):
    assert pt["_gender"].to_list() == []  # navigable, FHIRPath has no _x elements
    with pytest.raises(ValueError):
        pt.name[::2]
    with pytest.raises(TypeError):
        pt.name["a":]
    assert pt.name.given[-10:].to_list() == ["Peter", "James", "Jim"]


def test_repr_does_not_raise(pt):
    assert repr(pt.gender) == "FHIRPath(['male'])"
    failing = FHIRPath(PATIENT, strict=True).nmae
    assert repr(failing).startswith("FHIRPath(<error: Patient has no element 'nmae'")


def test_strict_mode():
    strict = FHIRPath(PATIENT, strict=True)
    assert strict.name.given.to_list() == ["Peter", "James", "Jim"]
    assert strict.Patient.gender.to_list() == ["male"]
    with pytest.raises(EvaluationError, match="no element 'nmae'"):
        strict.nmae.to_list()
    with pytest.raises(EvaluationError):
        strict.gender.foo.to_list()
    assert strict.gender.extension.to_list() == []
    assert FHIRPath(PATIENT).nmae.to_list() == []  # lenient by default
    encounter = {
        "resourceType": "Encounter",
        "status": "completed",
        "period": {"start": "2024"},
    }
    with pytest.raises(EvaluationError):  # R5 typing: Encounter.period does not exist
        FHIRPath(encounter, strict=True).period.to_list()


def test_dir_lists_elements(pt):
    names = dir(pt.name)
    assert "given" in names and "family" in names and "where" in names
    assert "deceased" in dir(pt)  # choice elements by their base name
    assert "deceasedBoolean" not in dir(pt)
