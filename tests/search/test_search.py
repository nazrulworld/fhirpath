# _*_ coding: utf-8 _*_
import re
import warnings
from urllib.parse import urlencode

import pytest
from fhir.resources.R4B.medicationrequest import MedicationRequest
from fhir.resources.R4B.observation import Observation
from fhir.resources.R4B.patient import Patient
from fhir.resources.R4B.practitioner import Practitioner
from pytest import raises

from fhirpath import Q_
from fhirpath.enums import FHIR_VERSION, OPERATOR, MatchType, SortOrderType
from fhirpath.search.exceptions import ValidationError
from fhirpath.search.interfaces.fql import IGroupTerm
from fhirpath.search.search import AsyncSearch, Search, SearchContext

__author__ = "Md Nazrul Islam<email2nazrul@gmail.com>"


def test_params_definition(engine):
    """ """
    definition = SearchContext(
        engine=engine, resource_type="Organization"
    ).get_parameters_definition(FHIR_VERSION.R4)
    # every branch of the expression is kept: name matches name or alias
    assert definition[0].name.expression == "Organization.name | Organization.alias"
    assert definition[0].name.element_paths() == [
        "Organization.name",
        "Organization.alias",
    ]


def test_parse_query_string():
    """ """
    params = (
        ("status:not", "completed"),
        ("status", "active"),
        ("code", "http://acme.org/conditions/codes|ha125"),
        ("probability", "gt0.8"),
        ("date", "ge2010-01-01"),
        ("date", "le2011-12-31"),
        ("alue-quantity", "5.4|http://unitsofmeasure.org|mg"),
        ("definition:below", "http:http://acme.com/some-profile"),
        ("code", "http://loinc.org|1234-5&subject.name=peter"),
        ("_sort", "status,-date,category"),
        ("_count", "1"),
        ("medication.ingredient-code", "abc"),
        ("_include", "Observation:related-target"),
    )

    result = Search.parse_query_string(urlencode(params))
    assert len(result.getall("code")) == 2
    assert len(result.getall("date")) == 2
    assert len(result.getall("medication.ingredient-code")) == 1


def test_prepare_params(engine):
    """ """
    context = SearchContext(engine, "Task")
    params = (
        ("status:not", "completed"),
        ("status", "active"),
        ("code", "http://acme.org/conditions/codes|ha125"),
        ("probability", "gt0.8"),
        ("date", "ge2010-01-01"),
        ("date", "le2011-12-31"),
        ("code", "http://loinc.org|1234-5&subject.name=peter"),
        ("_sort", "status,-date,category"),
        ("_count", "1"),
    )

    fhir_search = Search(context, params=params)
    # xxx: should be 2 as :not could be normalized? anyway we will figure it out
    assert len(fhir_search.search_params.getall("status")) == 1
    # should be gone from normal search params
    assert len(fhir_search.search_params.getall("_sort", [])) == 0
    assert "_count" not in fhir_search.search_params


def test_parameter_normalization(engine):
    """ """
    context = SearchContext(engine, "Task")

    # TODO we need the [0] because normalize_param returns a list to handle the
    # case where we search on several resource types
    path_, value_pack, modifier = context.normalize_param("status:not", ["completed"])[
        0
    ]
    # single valued
    assert isinstance(value_pack, tuple)
    # OPERATOR
    assert value_pack[0] == "eq"
    # actual value
    assert value_pack[1] == "completed"

    field_name, value_pack, modifier = context.normalize_param(
        "authored-on", ["ge2010-01-01", "le2011-12-31"]
    )[0]
    assert modifier is None
    assert isinstance(value_pack, list)
    assert len(value_pack) == 2
    # OPERATOR
    assert value_pack[0][0] == "ge"
    # actual value
    assert value_pack[0][1] == "2010-01-01"

    # test with escape comma(,)
    field_name, value_pack, modifier = context.normalize_param(
        "code",
        [
            "http://acme.org/conditions/codes|ha125",
            "http://loinc.org|1\\,234-5&subject.name=peter",
        ],
    )[0]
    assert isinstance(value_pack, list)
    # OPERATOR
    assert value_pack[1][0] == "eq"
    # actual value
    assert value_pack[1][1] == "http://loinc.org|1\\,234-5&subject.name=peter"

    # Test IN Operator
    field_name, value_pack, modifier = context.normalize_param(
        "_lastUpdated", ["le2019-09-12T13:20:44+0000,2018-09-12T13:20:44+0000"]
    )[0]
    assert isinstance(value_pack, tuple)
    operator_, values = value_pack
    assert operator_ is None
    assert len(values) == 2
    assert values[0][1] == "2019-09-12T13:20:44+0000"

    # Test AND+IN Operator
    field_name, value_pack, modifier = context.normalize_param(
        "_id", ["567890", "998765555554678,45555555555567"]
    )[0]
    assert isinstance(value_pack, list)
    assert isinstance(value_pack[0], tuple)
    assert isinstance(value_pack[1][1], list)


def test_composite_parameter_normalization(engine):
    """ """
    context = SearchContext(engine, "ChargeItemDefinition")
    normalize_value = context.normalize_param("context-type-quantity", ["HL7$99"])
    assert len(normalize_value) == 2
    assert normalize_value[0][0].path.endswith(".code")
    # value.as(Quantity) | value.as(Range)
    assert len(normalize_value[1]) == 2
    assert normalize_value[1][1][0].path.endswith(".valueRange") is True

    context = SearchContext(engine, "Observation")
    normalize_value = context.normalize_param(
        "code-value-quantity", ["http://loinc.org|11557-6$6.2"]
    )
    assert isinstance(normalize_value[1], tuple)


def test_parameter_normalization_with_space_as(engine):
    """ """
    context = SearchContext(engine, "MedicationRequest")

    path_, value_pack, _ = context.normalize_param(
        "code", ["http://acme.org/conditions/codes|ha125"]
    )[0]
    # single valued
    assert isinstance(value_pack, tuple)
    assert path_.path == "MedicationRequest.medicationCodeableConcept"


def test_parameter_normalization_empty_value(engine):
    context = SearchContext(engine, "MedicationRequest")
    # normalize a param with an empty value: it should be ignored
    params = context.normalize_param("code", [""])
    assert len(params) == 0


def test_parameter_normalization_prefix(engine):
    """ """
    # number
    context = SearchContext(engine, "MolecularSequence")
    _, value_pack, _ = context.normalize_param("variant-end", ["gt1"])[0]
    assert value_pack == ("gt", "1")

    # quantity
    context = SearchContext(engine, "Substance")
    _, value_pack, _ = context.normalize_param("quantity", ["ne1"])[0]
    assert value_pack == ("ne", "1")

    # date
    context = SearchContext(engine, "Patient")
    _, value_pack, _ = context.normalize_param("death-date", ["lt1980"])[0]
    assert value_pack == ("lt", "1980")

    # string
    _, value_pack, _ = context.normalize_param("name", ["leslie"])[0]
    assert value_pack == ("eq", "leslie")

    # token
    _, value_pack, _ = context.normalize_param("language", ["nepalese"])[0]
    assert value_pack == ("eq", "nepalese")

    # reference
    _, value_pack, _ = context.normalize_param("organization", ["necker"])[0]
    # a bare id is qualified with the parameter's target type
    # (https://hl7.org/fhir/R4/search.html#reference)
    assert value_pack == ("eq", "Organization/necker")


def test_create_term(engine):
    """ """
    context = SearchContext(engine, "Task")
    params = (
        ("status:not", "completed"),
        ("status", "active"),
        ("code", "http://acme.org/conditions/codes|ha125"),
        ("probability", "gt0.8"),
        ("authored-on", "ge2019-07-17T19:32:59.991658"),
        ("authored-on", "le2013-01-17T19:32:59.991658"),
        ("code", "http://loinc.org|1\\,234-5&subject.name=peter"),
        ("_sort", "status,-date,category"),
        ("_count", "1"),
    )

    fhir_search = Search(context, params=params)

    path_, value_pack, modifier = context.normalize_param("status:not", ["completed"])[
        0
    ]
    term = fhir_search.create_term(path_, value_pack, modifier)
    term.finalize(fhir_search.context.engine)

    assert term.unary_operator == OPERATOR.neg
    assert term.arithmetic_operator == OPERATOR.and_
    assert term.value.value == "completed"

    path_, value_pack, modifier = context.normalize_param(
        "authored-on", ["ge2019-07-17T19:32:59.991658", "le2013-01-17T19:32:59.991658"]
    )[0]
    term = fhir_search.create_term(path_, value_pack, modifier)
    term.finalize(fhir_search.context.engine)

    # Now term should transformed as group of terms
    # as we see authored-on has multiple value
    assert IGroupTerm.providedBy(term) is True
    assert len(term.terms) == 2
    assert term.match_operator == MatchType.ANY
    assert term.arithmetic_operator is None


def test_create_codeableconcept_term(engine):
    """ """
    context = SearchContext(engine, "Task")
    params = (
        ("code", "http://acme.org/conditions/codes|ha125"),
        ("code", "http://terminology.hl7.org/CodeSystem/task-performer-type|"),
        ("code", "|performer"),
        ("code:text", "Performer"),
        ("code:not", "http://loinc.org|1\\,234-5&subject.name=peter"),
    )

    fhir_search = Search(context, params=params)

    path_, value_pack, modifier = context.normalize_param(
        "code",
        [
            "http://acme.org/conditions/codes|ha125",
            "http://terminology.hl7.org/CodeSystem/task-performer-type|",
            "|performer",
        ],
    )[0]
    terms = fhir_search.create_codeableconcept_term(path_, value_pack, modifier)
    [t.finalize(fhir_search.context.engine) for t in terms]

    assert IGroupTerm.providedBy(terms[0]) is True
    code1_group = terms[0]
    assert code1_group.terms[0].path.path == "Task.code.coding.system"
    assert code1_group.terms[1].path.path == "Task.code.coding.code"

    assert IGroupTerm.providedBy(terms[1]) is True
    assert IGroupTerm.providedBy(terms[2]) is True

    code2_group = terms[1]
    assert code2_group.terms[0].path.path == "Task.code.coding.system"

    code3_group = terms[2]
    assert code3_group.terms[0].path.path == "Task.code.coding.code"

    path_, value_pack, modifier = context.normalize_param("code:text", ["Performer"])[0]

    term = fhir_search.create_codeableconcept_term(path_, value_pack, modifier)
    term.finalize(fhir_search.context.engine)
    assert term.terms[0].path.path == "Task.code.text"


def test_create_identifier_term(engine):
    """ """
    context = SearchContext(engine, "Task")
    params = (
        ("identifier", "http://example.com/fhir/identifier/mrn|123456"),
        ("identifier", "http://terminology.hl7.org/CodeSystem/task-performer-type|"),
        ("identifier", "|performer"),
        ("identifier:text", "Performer"),
        ("identifier:not", "http://example.com/fhir/identifier/mrn|123456"),
    )

    fhir_search = Search(context, params=params)
    path_, value_pack, modifier = context.normalize_param(
        "identifier",
        [
            "http://example.com/fhir/identifier/mrn|123456",
            "http://terminology.hl7.org/CodeSystem/task-performer-type|",
            "|performer",
        ],
    )[0]
    terms = fhir_search.create_identifier_term(path_, value_pack, modifier)
    [t.finalize(fhir_search.context.engine) for t in terms]

    assert IGroupTerm.providedBy(terms[0]) is True
    identifier_group = terms[0]
    assert identifier_group.terms[0].path.path == "Task.identifier.system"
    assert identifier_group.terms[1].path.path == "Task.identifier.value"

    assert terms[1].terms[0].path.path == "Task.identifier.system"
    assert terms[2].terms[0].path.path == "Task.identifier.value"

    path_, value_pack, modifier = context.normalize_param(
        "identifier:text", ["Performer"]
    )[0]
    term = fhir_search.create_identifier_term(path_, value_pack, modifier)
    term.finalize(fhir_search.context.engine)

    assert term.terms[0].path.path == "Task.identifier.type.text"

    path_, value_pack, modifier = context.normalize_param(
        "identifier:not", ["http://example.com/fhir/identifier/mrn|123456"]
    )[0]
    term = fhir_search.create_identifier_term(path_, value_pack, modifier)
    term.finalize(fhir_search.context.engine)

    assert term.terms[0].unary_operator == OPERATOR.neg


def test_create_quantity_term(engine):
    """ """
    context = SearchContext(engine, "ChargeItem")
    params = (
        ("quantity", "5.4|http://unitsofmeasure.org|mg"),
        ("quantity", "lt5.1||mg"),
        ("quantity", "5.40e-3"),
        ("quantity:not", "ap5.4|http://unitsofmeasure.org|mg"),
    )
    fhir_search = Search(context, params=params)
    path_, value_pack, modifier = context.normalize_param(
        "quantity", ["5.4|http://unitsofmeasure.org|mg", "lt5.1||mg", "5.40e-3"]
    )[0]
    terms = fhir_search.create_quantity_term(path_, value_pack, modifier)
    [t.finalize(fhir_search.context.engine) for t in terms]

    assert IGroupTerm.providedBy(terms[0]) is True
    quantity_group = terms[0]
    assert quantity_group.terms[0].path.path == "ChargeItem.quantity.value"
    assert quantity_group.terms[1].path.path == "ChargeItem.quantity.system"
    assert quantity_group.terms[2].path.path == "ChargeItem.quantity.code"

    assert terms[1].terms[1].path.path == "ChargeItem.quantity.unit"
    assert float(terms[2].value.value) == float("5.40e-3")


def test_sa_term(engine):
    """ """
    context = SearchContext(engine, "Organization")
    params = (("_id:below", "fo"),)

    fhir_search = Search(context, params=params)

    path_, value_pack, modifier = context.normalize_param("_id:below", ["fo"])[0]
    term = fhir_search.create_term(path_, value_pack, modifier)
    term.finalize(fhir_search.context.engine)

    assert term.comparison_operator == OPERATOR.sa


def test_sort_attachment(engine):
    """ """
    context = SearchContext(engine, "Task")
    params = (("status", "active"), ("_sort", "status,-modified"), ("_count", "100"))
    fhir_search = Search(context, params=params)
    builder = Q_(context.resource_types, context.engine)
    builder = fhir_search.attach_sort_terms(builder)

    assert len(builder._sort) == 2
    assert builder._sort[1].order == SortOrderType.DESC


def test_limit_attachment(engine):
    """ """
    context = SearchContext(engine, "Task")
    params = (("status", "active"), ("_sort", "status,-modified"), ("_count", "100"))
    fhir_search = Search(context, params=params)
    builder = Q_(context.resource_types, context.engine)
    builder = fhir_search.attach_limit_terms(builder)

    assert builder._limit.limit == 100
    assert builder._limit.offset == 0

    params = (
        ("status", "active"),
        ("_sort", "status,-modified"),
        ("_count", "100"),
        ("page", "4"),
    )
    fhir_search = Search(context, params=params)
    builder = Q_(context.resource_types, context.engine)
    builder = fhir_search.attach_limit_terms(builder)

    assert builder._limit.offset == 300


def test_build_query_from_search_params(engine):
    """ """
    context = SearchContext(engine, "ChargeItem")
    params = (
        ("subject", "Patient/PAT001"),
        ("quantity", "5.4|http://unitsofmeasure.org|mg"),
        ("quantity", "lt5.9||mg"),
        ("quantity", "5.40e-3"),
        ("quantity:not", "gt5.4|http://unitsofmeasure.org|mg"),
    )
    fhir_search = Search(context, params=params)
    builder = Q_(fhir_search.context.resource_types, fhir_search.context.engine)
    terms_container = list()
    for param_name in set(fhir_search.search_params):
        raw_value = list(fhir_search.search_params.getall(param_name, []))
        normalized_data = context.normalize_param(param_name, raw_value)
        fhir_search.add_term(normalized_data, terms_container)

    builder = builder.where(*terms_container)
    builder.finalize()
    query = builder.get_query()
    assert len(query.get_element()) == 1
    # 4 + 1
    assert len(query.get_where()) == 5


def test_build_result(engine):
    """ """
    search_context = SearchContext(engine, "Organization")
    params = (
        ("active", "true"),
        ("_lastUpdated", "2010-05-28T05:35:56+00:00"),
        ("_profile", "http://hl7.org/fhir/Organization"),
        ("identifier", "urn:oid:2.16.528.1|91654"),
        ("type", "http://hl7.org/fhir/organization-type|prov"),
        ("address-postalcode", "9100 AA"),
        ("address", "Den Burg"),
        ("_sort", "_id"),
        ("_count", "100"),
        ("page", "4"),
    )
    fhir_search = Search(search_context, params=params)
    query_result = fhir_search.build()
    assert query_result.__class__.__name__ == "QueryResult"


def test_search_result(es_data, engine):
    """ """
    search_context = SearchContext(engine, "Organization")
    params = (
        ("active", "true"),
        ("_lastUpdated", "2010-05-28T05:35:56+00:00"),
        ("_profile", "http://hl7.org/fhir/Organization"),
        ("identifier", "urn:oid:2.16.528.1|91654"),
        ("type", "http://hl7.org/fhir/organization-type|prov"),
        ("address-postalcode", "9100 AA"),
        ("address", "Den Burg"),
    )
    fhir_search = Search(search_context, params=params)

    bundle = fhir_search()
    assert bundle.total == 1


def test_search_result_as_json(es_data, engine):
    """ """
    search_context = SearchContext(engine, "Organization")
    params = (
        ("active", "true"),
        ("_lastUpdated", "2010-05-28T05:35:56+00:00"),
        ("_profile", "http://hl7.org/fhir/Organization"),
        ("identifier", "urn:oid:2.16.528.1|91654"),
        ("type", "http://hl7.org/fhir/organization-type|prov"),
        ("address-postalcode", "9100 AA"),
        ("address", "Den Burg"),
    )
    fhir_search = Search(search_context, params=params)

    bundle = fhir_search(as_json=True)
    assert bundle["resourceType"] == "Bundle"
    assert bundle["total"] == 1
    assert isinstance(bundle["entry"][0], dict)


def test_search_missing_modifier(es_data, engine):
    """ """
    search_context = SearchContext(engine, "Organization")
    params = (("active:missing", "false"),)
    fhir_search = Search(search_context, params=params)

    bundle = fhir_search()
    assert len(bundle.entry) == 1


def test_in_search(es_data, engine):
    """ """
    search_context = SearchContext(engine, "Organization")
    params = (
        ("active", "true"),
        ("address", "Den Burg,Fake Lane"),
        ("_profile", "http://hl7.org/fhir/Organization,http://another"),
    )
    fhir_search = Search(search_context, params=params)

    bundle = fhir_search()
    assert bundle.total == 1


def test_composite_param_search(es_data, engine):
    """ """
    search_context = SearchContext(engine, "DocumentReference")
    params = (("relationship", "appends$ref1"),)
    fhir_search = Search(search_context, params=params)

    bundle = fhir_search()
    assert bundle.total == 1

    search_context = SearchContext(engine, "Observation")
    params = (("code-value-quantity", "http://loinc.org|718-7$7.2"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1


def test_codeableconcept_with_not_modifier(es_data, engine):
    """ """
    # test with single
    search_context = SearchContext(engine, "ChargeItem")
    params = (("code:not", "http://snomed.info/sct|01510"),)
    fhir_search = Search(search_context, params=params)

    bundle = fhir_search()
    assert bundle.total == 0

    params = (("code:not", "http://snomed.info/sct|01510,http://lonic.org|1510-9"),)
    fhir_search = Search(search_context, params=params)

    bundle = fhir_search()
    assert bundle.total == 0


def test_search_result_with_below_modifier(es_data, engine):
    """ """
    search_context = SearchContext(engine, "Organization")
    params = (("name:below", "Burge"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1
    # little bit complex
    search_context = SearchContext(engine, "Patient")
    params = (("identifier:below", "|2403"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    params = (("given:below", "Ele,Eve"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    params = (("gender:below", "ma,naz"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1


def test_search_result_with_above_modifier(es_data, engine):
    """ """
    # little bit complex
    search_context = SearchContext(engine, "Patient")
    params = (("identifier:above", "|0002"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    search_context = SearchContext(engine, "Organization")
    params = (("name:above", "Medical Center"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1


def test_search_result_with_contains_modifier(es_data, engine):
    """ """
    # little bit complex
    search_context = SearchContext(engine, "Patient")
    params = (("identifier:contains", "|365"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    params = (("given:contains", "ect"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    search_context = SearchContext(engine, "Organization")
    params = (("name:contains", "Medical"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1


@pytest.mark.asyncio
async def test_async_search_result_with_contains_modifier(es_data, async_engine):
    """ """
    # little bit complex
    search_context = SearchContext(async_engine, "Patient")
    params = (("identifier:contains", "|365"),)
    fhir_search = AsyncSearch(search_context, params=params)
    bundle = await fhir_search()
    assert bundle.total == 1

    params = (("given:contains", "ect"),)
    fhir_search = AsyncSearch(search_context, params=params)
    bundle = await fhir_search()
    assert bundle.total == 1

    search_context = SearchContext(async_engine, "Organization")
    params = (("name:contains", "Medical"),)
    fhir_search = AsyncSearch(search_context, params=params)
    bundle = await fhir_search()
    assert bundle.total == 1


def test_search_result_with_exact_modifier(es_data, engine):
    """ """
    search_context = SearchContext(engine, "Patient")

    params = (("family:exact", "Saint"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    params = (("family:exact", "Other"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0

    params = (("family:exact", "Sain"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0

    params = (("family:exact", "saint"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0

    params = (("family:exact", "Sàint"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0


def test_search_identifier_modifier(es_data, engine):
    search_context = SearchContext(engine, "Observation")

    params = (("subject:identifier", "240365-0002"),)
    bundle = Search(search_context, params=params)()
    assert bundle.total == 1

    params = (("subject:identifier", "123465789"),)
    bundle = Search(search_context, params=params)()
    assert bundle.total == 0

    # [param-ref]:identifier=[system]|[value]: the value of [code] matches an
    # reference.identifier.value, and the value of [system] matches the system
    # property of the Identifier
    params = (
        (
            "subject:identifier",
            "CPR|240365-0002",
        ),
    )
    bundle = Search(search_context, params=params)()
    assert bundle.total == 1

    params = (
        (
            "subject:identifier",
            "CPR|123456789",
        ),
    )
    bundle = Search(search_context, params=params)()
    assert bundle.total == 0

    # [param-ref]:identifier=|[code]: the value of [code] matches a
    # reference.identifier.value, and the Identifier has no system property
    # (https://hl7.org/fhir/R4/search.html#token). The stored identifier has the
    # system "CPR", so it must not match.
    params = (("subject:identifier", "|240365-0002"),)
    bundle = Search(search_context, params=params)()
    assert bundle.total == 0

    params = (("subject:identifier", "|123456789"),)
    bundle = Search(search_context, params=params)()
    assert bundle.total == 0

    # [param-ref]:identifier=[system]|: any element where the value of [system] matches
    # the system property of the Identifier
    params = (
        (
            "subject:identifier",
            "CPR|",
        ),
    )
    bundle = Search(search_context, params=params)()
    assert bundle.total == 1

    params = (("subject:identifier", "other|"),)
    bundle = Search(search_context, params=params)()
    assert bundle.total == 0


def test_issue9_multiple_negative_terms_not_working(es_data, engine):
    """https://github.com/nazrulworld/fhirpath/issues/9"""
    search_context = SearchContext(engine, "Task")
    params = (("status:not", "ready,cancelled"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1


@pytest.mark.asyncio
async def test_async_issue9_multiple_negative_terms_not_working(es_data, async_engine):
    """https://github.com/nazrulworld/fhirpath/issues/9"""
    search_context = SearchContext(async_engine, "Task")
    params = (("status:not", "ready,cancelled"),)
    fhir_search = AsyncSearch(search_context, params=params)
    bundle = await fhir_search()
    assert bundle.total == 1


def test_search_negative_address(es_data, engine):
    """ """
    search_context = SearchContext(engine, "Organization")
    params = (("address:not", "Den Burg"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0

    params = (("address-postalcode:not", "9105 PZ"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0
    params = (
        (
            "_profile:not",
            "urn:oid:002.160,urn:oid:002.260,http://hl7.org/fhir/Other",
        ),
    )
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0


def test_issue8_without_param(es_data, engine):
    """ """
    search_context = SearchContext(engine, "Organization")
    fhir_search = Search(search_context)
    bundle = fhir_search()
    assert bundle.total == 1


def test_search_include(es_data, engine):
    # typed _include
    search_context = SearchContext(engine, "Observation")
    params = (("_include", "Observation:subject:Patient"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1
    assert len(bundle.entry) == 2
    assert isinstance(bundle.entry[0].resource, Observation)
    assert isinstance(bundle.entry[1].resource, Patient)

    # untyped _include
    search_context = SearchContext(engine, "Observation")
    params = (("_include", "Observation:subject"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1
    assert len(bundle.entry) == 2
    assert isinstance(bundle.entry[0].resource, Observation)
    assert isinstance(bundle.entry[1].resource, Patient)

    # many types
    search_context = SearchContext(engine, "Observation")
    params = (
        ("_include", "Observation:subject:Patient"),
        ("_include", "Observation:subject:Location"),
    )
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1
    assert len(bundle.entry) == 2
    assert isinstance(bundle.entry[0].resource, Observation)
    assert isinstance(bundle.entry[1].resource, Patient)

    # .where(resolve() is Resource) constraint
    search_context = SearchContext(engine, "Observation")
    params = (("_include", "Observation:patient"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1
    assert len(bundle.entry) == 2

    # many references
    search_context = SearchContext(engine, "Observation")
    params = (
        ("_include", "Observation:subject:Patient"),
        ("_include", "Observation:performer"),
    )
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1
    assert len(bundle.entry) == 3
    assert isinstance(bundle.entry[0].resource, Observation)
    assert isinstance(bundle.entry[1].resource, Patient)
    assert isinstance(bundle.entry[2].resource, Practitioner)

    # bad syntax
    search_context = SearchContext(engine, "Observation")
    params = (("_include", "subject"),)
    fhir_search = Search(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "bad _include param 'subject', "
            "should be Resource:search_param[:target_type]"
        ),
    ):
        fhir_search()

    # bad searchparam
    search_context = SearchContext(engine, "Observation")
    params = (("_include", "Observation:category"),)
    fhir_search = Search(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "search parameter Observation.category "
            "must be of type 'reference', got token"
        ),
    ):
        fhir_search()

    # unknown searchparam
    search_context = SearchContext(engine, "Observation")
    params = (("_include", "Observation:unknown"),)
    fhir_search = Search(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "No search definition is available for search "
            "parameter ``unknown`` on Resource ``Observation``."
        ),
    ):
        fhir_search()

    # bad target
    search_context = SearchContext(engine, "Observation")
    params = (("_include", "Observation:subject:DocumentReference"),)
    fhir_search = Search(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "the search param Observation.subject may refer "
            "to Group, Device, Patient, Location"
            ", not to DocumentReference"
        ),
    ):
        fhir_search()


def test_search_has(es_data, engine):
    # found
    search_context = SearchContext(engine, "Patient")
    params = (("_has:Observation:patient:code", "718-7"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1
    assert isinstance(bundle.entry[0].resource, Patient)

    # not found
    search_context = SearchContext(engine, "Patient")
    params = (("_has:Observation:patient:code", "XXX-YYY"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0

    # chained parameter inside the reverse chain: patients with an observation
    # performed by practitioner "Careful"
    search_context = SearchContext(engine, "Patient")
    params = (("_has:Observation:patient:performer:Practitioner.family", "Careful"),)
    bundle = Search(search_context, params=params)()
    assert bundle.total == 1
    assert isinstance(bundle.entry[0].resource, Patient)

    # several _has parameters are ANDed
    search_context = SearchContext(engine, "Patient")
    params = (
        ("_has:Observation:patient:code", "718-7"),
        ("_has:Observation:patient:performer:Practitioner.family", "Nobody"),
    )
    assert Search(search_context, params=params)().total == 0

    # bad syntax
    search_context = SearchContext(engine, "Patient")
    params = (("_has:Observation:patient", "718-7"),)
    fhir_search = Search(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "bad _has param '_has:Observation:patient', "
            "should be _has:Resource:ref_search_param:value_search_param=value"
        ),
    ):
        fhir_search()

    # bad searchparam
    search_context = SearchContext(engine, "Patient")
    params = (("_has:Observation:category:code", "something"),)
    fhir_search = Search(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "search parameter Observation.category must be "
            "of type 'reference', got token"
        ),
    ):
        fhir_search()

    # unknown searchparam
    search_context = SearchContext(engine, "Patient")
    params = (("_has:Observation:unknown:code", "something"),)
    fhir_search = Search(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "No search definition is available for search "
            "parameter ``unknown`` on Resource ``Observation``."
        ),
    ):
        fhir_search()

    # bad target
    search_context = SearchContext(engine, "Patient")
    params = (("_has:Observation:encounter:identifier", "something"),)
    fhir_search = Search(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "invalid reference Observation.encounter (Encounter,EpisodeOfCare) "
            "in the current search context (Patient)"
        ),
    ):
        fhir_search()


def test_search_chaining(es_data, engine):
    def search(resource_type, *params):
        return Search(SearchContext(engine, resource_type), params=params)()

    # typed chain: Observation f005 -> Patient (family "Saint")
    bundle = search("Observation", ("subject:Patient.family", "Saint"))
    assert bundle.total == 1
    assert isinstance(bundle.entry[0].resource, Observation)

    # untyped chain, and a reference param limited to one target type
    assert search("Observation", ("subject.family", "Saint")).total == 1
    assert search("Observation", ("patient.gender", "male")).total == 1

    # chained token search on the target
    bundle = search(
        "Observation",
        ("performer:Practitioner.identifier", "http://www.acme.org/practitioners|23"),
    )
    assert bundle.total == 1

    # chains are ANDed with the other parameters and with each other
    assert (
        search(
            "Observation",
            ("patient.gender", "male"),
            ("performer:Practitioner.family", "Careful"),
        ).total
        == 1
    )
    assert (
        search(
            "Observation",
            ("patient.gender", "male"),
            ("performer:Practitioner.family", "Nobody"),
        ).total
        == 0
    )

    # no matching target
    assert search("Observation", ("subject:Patient.family", "Nobody")).total == 0

    # multi-level: the fixture Patient has no managing organization
    assert (
        search("Observation", ("subject:Patient.organization.name", "Burgers")).total
        == 0
    )

    # reverse chain inside a chain: observations of patients that have
    # an observation with code 718-7
    param = "subject:Patient._has:Observation:patient:code"
    assert search("Observation", (param, "718-7")).total == 1
    assert search("Observation", (param, "XXX-YYY")).total == 0

    # the chained parameter must be a reference
    with raises(
        ValidationError,
        match=re.escape(
            "chained search parameter Observation.code "
            "must be of type 'reference', got token"
        ),
    ):
        search("Observation", ("code.name", "x"))


@pytest.mark.asyncio
async def test_async_search_chaining(es_data, async_engine):
    search_context = SearchContext(async_engine, "Observation")
    params = (("subject:Patient.family", "Saint"),)
    bundle = await AsyncSearch(search_context, params=params)()
    assert bundle.total == 1

    search_context = SearchContext(async_engine, "Observation")
    params = (("subject:Patient.family", "Nobody"),)
    bundle = await AsyncSearch(search_context, params=params)()
    assert bundle.total == 0


def test_search_revinclude(es_data, engine):
    # untyped
    search_context = SearchContext(engine, "Patient")
    params = (("_revinclude", "Observation:subject"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1
    assert len(bundle.entry) == 2
    assert isinstance(bundle.entry[0].resource, Patient)
    assert isinstance(bundle.entry[1].resource, Observation)

    # typed
    search_context = SearchContext(engine, "Patient")
    params = (("_revinclude", "Observation:subject:Patient"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1
    assert len(bundle.entry) == 2
    assert isinstance(bundle.entry[0].resource, Patient)
    assert isinstance(bundle.entry[1].resource, Observation)

    # no results
    search_context = SearchContext(engine, "Location")
    params = (("_revinclude", "Observation:subject"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0
    assert len(bundle.entry) == 0

    # double _revinclude
    search_context = SearchContext(engine, "Patient")
    params = (
        ("_revinclude", "Observation:subject"),
        ("_revinclude", "MedicationRequest:subject"),
    )
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1
    assert len(bundle.entry) == 3
    assert isinstance(bundle.entry[0].resource, Patient)
    assert isinstance(bundle.entry[1].resource, Observation)
    assert isinstance(bundle.entry[2].resource, MedicationRequest)

    # with _has
    search_context = SearchContext(engine, "Patient")
    params = (
        ("_has:Observation:patient:code", "718-7"),
        ("_revinclude", "Observation:subject"),
    )
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1
    assert len(bundle.entry) == 2
    assert isinstance(bundle.entry[0].resource, Patient)
    assert isinstance(bundle.entry[1].resource, Observation)

    # bad syntax
    search_context = SearchContext(engine, "Patient")
    params = (("_revinclude", "subject"),)
    fhir_search = Search(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "bad _revinclude param 'subject', should be "
            "Resource:search_param[:target_type]"
        ),
    ):
        fhir_search()

    # bad syntax
    search_context = SearchContext(engine, "Patient")
    params = (("_revinclude", "Observation:subject:too:long"),)
    fhir_search = Search(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "bad _revinclude param 'Observation:subject:too:long', "
            "should be Resource:search_param[:target_type]"
        ),
    ):
        fhir_search()

    # bad searchparam
    search_context = SearchContext(engine, "Patient")
    params = (("_revinclude", "Observation:category"),)
    fhir_search = Search(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "search parameter Observation.category must "
            "be of type 'reference', got token"
        ),
    ):
        fhir_search()

    # unknown searchparam
    search_context = SearchContext(engine, "Patient")
    params = (("_revinclude", "Observation:unknown:code"),)
    fhir_search = Search(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "No search definition is available for search "
            "parameter ``unknown`` on Resource ``Observation``."
        ),
    ):
        fhir_search()

    # bad target
    search_context = SearchContext(engine, "Patient")
    params = (("_revinclude", "Observation:encounter:identifier"),)
    fhir_search = Search(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "invalid reference Observation.encounter (Encounter,EpisodeOfCare) "
            "in the current search context (Patient)"
        ),
    ):
        fhir_search()


@pytest.mark.asyncio
async def test_async_search_revinclude(es_data, async_engine):
    # untyped
    search_context = SearchContext(async_engine, "Patient")
    params = (("_revinclude", "Observation:subject"),)
    fhir_search = AsyncSearch(search_context, params=params)
    bundle = await fhir_search()
    assert bundle.total == 1
    assert len(bundle.entry) == 2
    assert isinstance(bundle.entry[0].resource, Patient)
    assert isinstance(bundle.entry[1].resource, Observation)

    # typed
    search_context = SearchContext(async_engine, "Patient")
    params = (("_revinclude", "Observation:subject:Patient"),)
    fhir_search = AsyncSearch(search_context, params=params)
    bundle = await fhir_search()
    assert bundle.total == 1
    assert len(bundle.entry) == 2
    assert isinstance(bundle.entry[0].resource, Patient)
    assert isinstance(bundle.entry[1].resource, Observation)

    # no results
    search_context = SearchContext(async_engine, "Location")
    params = (("_revinclude", "Observation:subject"),)
    fhir_search = AsyncSearch(search_context, params=params)
    bundle = await fhir_search()
    assert bundle.total == 0
    assert len(bundle.entry) == 0

    # double _revinclude
    search_context = SearchContext(async_engine, "Patient")
    params = (
        ("_revinclude", "Observation:subject"),
        ("_revinclude", "MedicationRequest:subject"),
    )
    fhir_search = AsyncSearch(search_context, params=params)
    bundle = await fhir_search()
    assert bundle.total == 1
    assert len(bundle.entry) == 3
    assert isinstance(bundle.entry[0].resource, Patient)
    assert isinstance(bundle.entry[1].resource, Observation)
    assert isinstance(bundle.entry[2].resource, MedicationRequest)

    # with _has
    search_context = SearchContext(async_engine, "Patient")
    params = (
        ("_has:Observation:patient:code", "718-7"),
        ("_revinclude", "Observation:subject"),
    )
    fhir_search = AsyncSearch(search_context, params=params)
    bundle = await fhir_search()
    assert bundle.total == 1
    assert len(bundle.entry) == 2
    assert isinstance(bundle.entry[0].resource, Patient)
    assert isinstance(bundle.entry[1].resource, Observation)

    # bad syntax
    search_context = SearchContext(async_engine, "Patient")
    params = (("_revinclude", "subject"),)
    fhir_search = AsyncSearch(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "bad _revinclude param 'subject', should be "
            "Resource:search_param[:target_type]"
        ),
    ):
        await fhir_search()

    # bad syntax
    search_context = SearchContext(async_engine, "Patient")
    params = (("_revinclude", "Observation:subject:too:long"),)
    fhir_search = AsyncSearch(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "bad _revinclude param 'Observation:subject:too:long', "
            "should be Resource:search_param[:target_type]"
        ),
    ):
        await fhir_search()

    # bad searchparam
    search_context = SearchContext(async_engine, "Patient")
    params = (("_revinclude", "Observation:category"),)
    fhir_search = AsyncSearch(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "search parameter Observation.category must "
            "be of type 'reference', got token"
        ),
    ):
        await fhir_search()

    # unknown searchparam
    search_context = SearchContext(async_engine, "Patient")
    params = (("_revinclude", "Observation:unknown:code"),)
    fhir_search = AsyncSearch(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "No search definition is available for search "
            "parameter ``unknown`` on Resource ``Observation``."
        ),
    ):
        await fhir_search()

    # bad target
    search_context = SearchContext(async_engine, "Patient")
    params = (("_revinclude", "Observation:encounter:identifier"),)
    fhir_search = AsyncSearch(search_context, params=params)
    with raises(
        ValidationError,
        match=re.escape(
            "invalid reference Observation.encounter (Encounter,EpisodeOfCare) "
            "in the current search context (Patient)"
        ),
    ):
        await fhir_search()


def test_search_fhirpath_reference_analyzer(es_data, engine):
    """References need to be indexed in a special way in order to be found"""
    search_context = SearchContext(engine, "Observation")

    # search Normal
    params = (("subject", "Patient/19c5245f-89a8-49f8-b244-666b32adb92e"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    # search by ID
    params = (("subject", "19c5245f-89a8-49f8-b244-666b32adb92e"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    # search by (wrong) ID
    params = (("subject", "29c5245f-89a8-49f8-b244-666b32adb92e"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0

    # search by resource_type (should not find anything)
    params = (("subject", "Patient"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0

    # test negative: search by last part
    params = (("subject:not", "19c5245f-89a8-49f8-b244-666b32adb92e"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0

    # test full URI with wrong last part
    params = (("subject", "Patient/fake245f-89a8-49f8-b244-666b32adb92e"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0

    # test full URI with wrong first part
    params = (("subject", "Device/19c5245f-89a8-49f8-b244-666b32adb92e"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0

    # search by resource_type as prefix
    params = (("subject:below", "Patient"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    # search by ID as suffix
    params = (("subject:above", "19c5245f-89a8-49f8-b244-666b32adb92e"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1


def test_searchparam_type_date_period_eq(es_data, engine):
    search_context = SearchContext(engine, "Encounter")
    params = (("date", "eq2015-01-17"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0

    search_context = SearchContext(engine, "CarePlan")
    params = (("date", "eq2017-06-01"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1


def test_searchparam_type_date_period_ne(es_data, engine):
    search_context = SearchContext(engine, "Encounter")
    params = (("date", "ne2015-01-17"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    search_context = SearchContext(engine, "CarePlan")
    params = (("date", "ne2017-06-01T17:00:00"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    params = (("date", "ne2017-06-01"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0


def test_searchparam_type_date_period_gt(es_data, engine):
    search_context = SearchContext(engine, "Encounter")
    params = (("date", "gt2015-01-20"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    search_context = SearchContext(engine, "CarePlan")
    params = (("date", "gt2017-06-01T17:00:00"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    params = (("date", "gt2017-06-02"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0


def test_searchparam_type_date_period_lt(es_data, engine):
    search_context = SearchContext(engine, "Encounter")
    params = (("date", "lt2015-01-20"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    search_context = SearchContext(engine, "CarePlan")
    params = (("date", "lt2017-06-01T15:00:00"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0


def test_searchparam_type_date_period_ge(es_data, engine):
    search_context = SearchContext(engine, "Encounter")
    params = (("date", "ge2015-01-20"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    search_context = SearchContext(engine, "CarePlan")
    params = (("date", "ge2017-06-01T17:00:00"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    params = (("date", "ge2017-06-01"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    params = (("date", "ge2017-06-02"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0


def test_searchparam_type_date_period_le(es_data, engine):
    search_context = SearchContext(engine, "Encounter")
    params = (("date", "le2015-01-20"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    search_context = SearchContext(engine, "CarePlan")
    params = (("date", "le2017-06-01T16:00:00"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    params = (("date", "le2017-06-01T15:00:00"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0


def test_searchparam_type_date_period_sa(es_data, engine):
    search_context = SearchContext(engine, "CarePlan")
    params = (("date", "sa2017-06-01T17:00:00"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0

    params = (("date", "sa2017-06-01T12:00:00"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1


@pytest.mark.asyncio
async def test_async_searchparam_type_date_period_sa(es_data, async_engine):
    search_context = SearchContext(async_engine, "CarePlan")
    params = (("date", "sa2017-06-01T17:00:00"),)
    fhir_search = AsyncSearch(search_context, params=params)
    bundle = await fhir_search()
    assert bundle.total == 0

    params = (("date", "sa2017-06-01T12:00:00"),)
    fhir_search = AsyncSearch(search_context, params=params)
    bundle = await fhir_search()
    assert bundle.total == 1


def test_searchparam_type_date_period_eb(es_data, engine):
    search_context = SearchContext(engine, "Encounter")
    params = (("date", "eb2019-01-20"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0

    search_context = SearchContext(engine, "CarePlan")
    params = (("date", "eb2017-06-01T18:00:00"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0

    params = (("date", "eb2019-01-20"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1


def test_searchparam_type_date_period_ap(es_data, engine):
    search_context = SearchContext(engine, "Encounter")
    params = (("date", "ap2015-01-17T16:00:00"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    params = (("date", "ap2015-01-16T16:00:00"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0

    params = (("date", "ap2019-01-20"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    search_context = SearchContext(engine, "CarePlan")
    params = (("date", "ap2017-06-01T17:00:00"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    params = (("date", "ap2017-06-01T19:00:00"),)
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 0


@pytest.mark.asyncio
async def test_async_searchparam_type_date_period_ap(es_data, async_engine):
    search_context = SearchContext(async_engine, "Encounter")
    params = (("date", "ap2015-01-17T16:00:00"),)
    fhir_search = AsyncSearch(search_context, params=params)
    bundle = await fhir_search()
    assert bundle.total == 1

    params = (("date", "ap2015-01-16T16:00:00"),)
    fhir_search = AsyncSearch(search_context, params=params)
    bundle = await fhir_search()
    assert bundle.total == 0

    params = (("date", "ap2019-01-20"),)
    fhir_search = AsyncSearch(search_context, params=params)
    bundle = await fhir_search()
    assert bundle.total == 1

    search_context = SearchContext(async_engine, "CarePlan")
    params = (("date", "ap2017-06-01T17:00:00"),)
    fhir_search = AsyncSearch(search_context, params=params)
    bundle = await fhir_search()
    assert bundle.total == 1

    params = (("date", "ap2017-06-01T19:00:00"),)
    fhir_search = AsyncSearch(search_context, params=params)
    bundle = await fhir_search()
    assert bundle.total == 0


def test_searchparam_ignored_pretty_format(es_data, engine):
    search_context = SearchContext(engine, "Encounter")
    params = (
        ("date", "ap2015-01-17T16:00:00"),
        ("_pretty", "true"),
        ("_format", "application/fhir+json"),
    )
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1

    search_context = SearchContext(engine, "Patient")
    params = (
        ("_pretty", "true"),
        ("_format", "application/fhir+json"),
    )
    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1


def test_searchparam_elements(es_data, engine):
    search_context = SearchContext(engine, "Patient")
    result = Search(search_context, query_string="_elements=identifier,active,link")()
    assert result.entry[0].resource.id is not None
    assert result.entry[0].resource.identifier is not None
    assert result.entry[0].resource.active is not None
    assert result.entry[0].resource.link is not None
    assert result.entry[0].resource.meta is None
    assert result.entry[0].resource.birthDate is None
    assert result.entry[0].resource.maritalStatus is None


def test_searchparam_unexisting_elements(es_data, engine):
    """Elements that don't exist should be ignored"""
    search_context = SearchContext(engine, "Patient")
    result = Search(search_context, query_string="_elements=active,unexisting")()
    assert result.entry[0].resource.id is not None
    assert result.entry[0].resource.identifier is None
    assert result.entry[0].resource.active is not None
    assert result.entry[0].resource.link is None
    assert result.entry[0].resource.meta is None
    assert result.entry[0].resource.birthDate is None
    assert result.entry[0].resource.maritalStatus is None


def test_searchparam_summary_true(es_data, engine):
    """Handle _summary=true
    Return a limited subset of elements from the resource. This subset SHOULD consist
    solely of all supported elements that are marked as "summary" in the base definition
    of the resource(s)
    """
    search_context = SearchContext(engine, "Patient")
    result = Search(search_context, params=(("_summary", "true"),))()
    assert result.entry[0].resource.text is None
    assert result.entry[0].resource.id is not None
    assert result.entry[0].resource.meta is not None
    assert (
        result.entry[0].resource.birthDate is not None
    )  # birthDate should not be in summary
    assert (
        result.entry[0].resource.maritalStatus is None
    )  # maritalStatus should not be in summary


@pytest.mark.asyncio
async def test_async_searchparam_summary_true(es_data, async_engine):
    """Handle _summary=true
    Return a limited subset of elements from the resource. This subset SHOULD consist
    solely of all supported elements that are marked as "summary" in the base definition
    of the resource(s)
    """
    search_context = SearchContext(async_engine, "Patient")
    result = await AsyncSearch(search_context, params=(("_summary", "true"),))()
    assert result.entry[0].resource.text is None
    assert result.entry[0].resource.id is not None
    assert result.entry[0].resource.meta is not None
    assert (
        result.entry[0].resource.birthDate is not None
    )  # birthDate should not be in summary
    assert (
        result.entry[0].resource.maritalStatus is None
    )  # maritalStatus should not be in summary


def test_searchparam_summary_false(es_data, engine):
    """Handle _summary=false
    Return all parts of the resource(s)
    """
    search_context = SearchContext(engine, "Patient")
    result = Search(search_context, params=(("_summary", "false"),))()
    assert result.entry[0].resource.text is not None
    assert result.entry[0].resource.id is not None
    assert result.entry[0].resource.meta is not None
    assert result.entry[0].resource.link is not None
    assert result.entry[0].resource.birthDate is not None


def test_searchparam_summary_text(es_data, engine):
    """Handle _summary=text
    Return only the "text" element, the 'id' element, the 'meta' element,
    and only top-level mandatory elements
    """
    search_context = SearchContext(engine, "Patient")
    result = Search(search_context, params=(("_summary", "text"),))()
    assert result.entry[0].resource.text is not None
    assert result.entry[0].resource.id is not None
    assert result.entry[0].resource.meta is not None
    assert result.entry[0].resource.link is not None  # link is a mandatory top element
    # communication would also be a mandatory top element but is not in the document
    assert result.entry[0].resource.birthDate is None  # birthDate is not mandatory


def test_searchparam_summary_data(es_data, engine):
    """Handle _summary=data
    Remove the text element
    """
    search_context = SearchContext(engine, "Patient")
    result = Search(search_context, params=(("_summary", "data"),))()
    assert result.entry[0].resource.text is None
    assert result.entry[0].resource.id is not None
    assert result.entry[0].resource.meta is not None
    assert result.entry[0].resource.link is not None
    assert result.entry[0].resource.birthDate is not None


@pytest.mark.asyncio
async def test_async_searchparam_summary_data(es_data, async_engine):
    """Handle _summary=data
    Remove the text element
    """
    search_context = SearchContext(async_engine, "Patient")
    result = await AsyncSearch(search_context, params=(("_summary", "data"),))()
    assert result.entry[0].resource.text is None
    assert result.entry[0].resource.id is not None
    assert result.entry[0].resource.meta is not None
    assert result.entry[0].resource.link is not None
    assert result.entry[0].resource.birthDate is not None


def test_searchparam_summary_count(es_data, engine):
    """Handle _summary=count
    Search only: just return a count of the matching resources, without returning the
    actual matches
    """
    search_context = SearchContext(engine, "Patient")
    result = Search(search_context, params=(("_summary", "count"),))()
    assert result.entry == []
    assert result.total == 1


@pytest.mark.asyncio
async def test_async_searchparam_summary_count(es_data, async_engine):
    """Handle _summary=count
    Search only: just return a count of the matching resources, without returning the
    actual matches
    """
    search_context = SearchContext(async_engine, "Patient")
    result = await AsyncSearch(search_context, params=(("_summary", "count"),))()
    assert result.entry == []
    assert result.total == 1


def test_search_patient_with_name(es_data, engine):
    """Issue:28"""
    # little bit complex
    search_context = SearchContext(engine, "Patient")
    params = (("name", "Jonson"), ("name", "Saint"))

    fhir_search = Search(search_context, params=params)
    bundle = fhir_search()
    assert bundle.total == 1


def test_strip_code_system():
    """Token search on a primitive ``code``: ``system|code`` and ``|code`` mean
    ``code`` (https://hl7.org/fhir/R4/search.html#token)."""
    from fhirpath.search.search import strip_code_system

    gender = "http://hl7.org/fhir/administrative-gender"
    assert strip_code_system(("eq", f"{gender}|female")) == ("eq", "female")
    assert strip_code_system(("eq", "|female")) == ("eq", "female")
    assert strip_code_system(("eq", "female")) == ("eq", "female")
    assert strip_code_system((None, [("eq", f"{gender}|male"), ("eq", "female")])) == (
        None,
        [("eq", "male"), ("eq", "female")],
    )


@pytest.mark.parametrize(
    "value, mode",
    [("accurate", "ACCURATE"), ("estimate", "ESTIMATE"), ("none", "NONE")],
)
def test_total_parameter_reaches_the_query(value, mode):
    """``_total`` (https://hl7.org/fhir/R4/search.html#total) is carried by the
    FQL query; engines decide how to compute it."""
    from fhirpath.enums import TotalMode
    from tests.search.postgresql._helpers import make_unit_engine

    engine = make_unit_engine()
    search = Search(SearchContext(engine, "Patient"), params=(("_total", value),))
    search.chained_references = []
    assert search.build()._query.get_total() is TotalMode[mode]


def test_total_parameter_rejects_unknown_values():
    from tests.search.postgresql._helpers import make_unit_engine

    engine = make_unit_engine()
    search = Search(SearchContext(engine, "Patient"), params=(("_total", "most"),))
    search.chained_references = []
    with pytest.raises(ValidationError, match="_total"):
        search.build()


@pytest.mark.parametrize(
    "value", ["2016", "2016-04", "2016-04-30", "2016-04-30T10:00Z"]
)
def test_partial_dates_on_instant_elements(value):
    """Search values may be less precise than an ``instant`` element
    (https://hl7.org/fhir/R4/search.html#date)."""
    from fhirpath.enums import FHIR_VERSION
    from fhirpath.search.utils import PathInfoContext

    context = PathInfoContext.context_from_path(
        "DocumentReference.date", FHIR_VERSION.R4
    )
    validated = context.validate_value(value)  # accepted (no ValueError)
    if len(value) <= 7:
        # year / month precision is kept as text; the engines expand it to a range
        assert validated == value


@pytest.mark.parametrize("value", ["2016-13", "2016-02-30"])
def test_impossible_dates_on_instant_elements(value):
    from fhirpath.enums import FHIR_VERSION
    from fhirpath.search.utils import PathInfoContext

    context = PathInfoContext.context_from_path(
        "DocumentReference.date", FHIR_VERSION.R4
    )
    with pytest.raises(ValueError):
        context.validate_value(value)


def test_choice_paths_that_cannot_match_are_skipped():
    """``Immunization.occurrence[x]`` has a string variant: a ``ge`` date prefix
    cannot apply to it and must not fail the search."""
    from tests.search.postgresql._helpers import make_unit_engine

    engine = make_unit_engine()
    search = Search(SearchContext(engine, "Immunization"), params=(("date", "ge2012"),))
    search.chained_references = []
    group = list(search.build()._query.get_where())[0]
    assert [str(t.path) for t in group.terms] == ["Immunization.occurrenceDateTime"]


def _unit_context(resource_type):
    from tests.search.postgresql._helpers import make_unit_engine

    return SearchContext(make_unit_engine(), resource_type)


@pytest.mark.parametrize(
    "resource_type, param",
    [
        ("Patient", "gender:foo"),  # unknown modifier
        ("Observation", "code:in"),  # FHIR token modifier, not implemented
        ("Observation", "code:not-in"),
        ("Observation", "category:of-type"),
        ("Patient", "birthdate:exact"),  # :exact applies to string only
        ("Patient", "birthdate:contains"),
        ("Observation", "code:exact"),
        ("Patient", "family:identifier"),  # :identifier applies to reference only
    ],
)
def test_unsupported_modifier_is_rejected(resource_type, param):
    """FR-010: a modifier the library does not implement for the parameter's type
    fails with an error naming the parameter and the modifier, instead of being
    ignored (https://hl7.org/fhir/R4/search.html#modifiers)."""
    name, modifier = param.split(":")
    with pytest.raises(ValidationError) as exc:
        _unit_context(resource_type).normalize_param(param, ["x"])
    assert f"'{name}'" in str(exc.value)
    assert f"':{modifier}'" in str(exc.value)


@pytest.mark.parametrize(
    "resource_type, param, value",
    [
        ("Patient", "family:missing", "true"),
        ("Patient", "birthdate:missing", "false"),
        ("Patient", "gender:not", "male"),
        ("Patient", "family:exact", "Hansen"),
        ("Patient", "family:contains", "ans"),
        ("Observation", "code:text", "glucose"),
        ("Observation", "code:below", "1234"),
        ("Observation", "code:above", "1234"),
        ("Observation", "subject:identifier", "http://a|1"),
        ("Observation", "subject:Patient", "pa"),
        ("Observation", "subject:below", "Patient"),
    ],
)
def test_fhir_modifiers_are_accepted(resource_type, param, value):
    """The FHIR R4 modifiers the library implements are accepted without warning
    (https://hl7.org/fhir/R4/search.html#modifiers)."""
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        assert _unit_context(resource_type).normalize_param(param, [value])


@pytest.mark.parametrize(
    "resource_type, param, value",
    [
        ("Patient", "family:exists", "true"),  # non-FHIR alias of :missing
        ("Patient", "address:not", "Den Burg"),  # :not is token-only in FHIR
        ("Patient", "name:below", "Burge"),  # :above/:below are not string modifiers
        ("Patient", "name:above", "Center"),
        ("Patient", "identifier:contains", "|365"),  # :contains is string-only
        ("Observation", "subject:not", "pa"),
    ],
)
def test_library_modifier_extensions_are_deprecated(resource_type, param, value):
    """Modifiers the library has long accepted outside the FHIR R4 rules keep
    working for one MINOR release, with a ``DeprecationWarning`` naming the
    parameter and modifier (constitution IV)."""
    name, modifier = param.split(":")
    with pytest.warns(DeprecationWarning, match=f"'{name}'.*':{modifier}'"):
        assert _unit_context(resource_type).normalize_param(param, [value])
