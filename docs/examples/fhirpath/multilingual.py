"""Work with text in more than one language with FHIRPath expressions.

FHIR marks the language of a whole resource with ``language``, of one element with
the ``language`` extension, and carries translations of a string in the
``translation`` extension. FHIRPath string functions count characters, not bytes,
so they work the same on Chinese, Japanese or accented text.

The same program written with the fluent API is ``fluent_multilingual.py``; both
print the same output.

FHIR release: R4. Backend: none (FHIRPath only). Install: ``fhirpath``.
"""

from typing import Any, Dict, List

from fhirpath.core import compile

LANGUAGE = "http://hl7.org/fhir/StructureDefinition/language"
TRANSLATION = "http://hl7.org/fhir/StructureDefinition/translation"


def translated(translations: Dict[str, str]) -> Dict[str, Any]:
    """The ``_text`` part of a string element carrying ``translation`` extensions."""
    return {
        "extension": [
            {
                "url": TRANSLATION,
                "extension": [
                    {"url": "lang", "valueCode": lang},
                    {"url": "content", "valueString": content},
                ],
            }
            for lang, content in translations.items()
        ]
    }


# Synthetic data (the same as in ``fluent_multilingual.py``).
PATIENT: Dict[str, Any] = {
    "resourceType": "Patient",
    "id": "pat-zh",
    "language": "zh-TW",
    "name": [
        {
            "use": "official",
            "text": "王小明",
            "family": "王",
            "given": ["小明"],
            "_text": {"extension": [{"url": LANGUAGE, "valueCode": "zh-TW"}]},
        },
        {
            "use": "usual",
            "text": "Wang Hsiao-Ming",
            "_text": {"extension": [{"url": LANGUAGE, "valueCode": "en"}]},
        },
    ],
    "address": [{"text": "臺北市中正區範例路一段1號", "city": "臺北市"}],
}

CONDITION: Dict[str, Any] = {
    "resourceType": "Condition",
    "id": "cond-zh",
    "language": "en",
    "subject": {"reference": "Patient/pat-zh"},
    "code": {
        "text": "Type 2 diabetes",
        "_text": translated({"zh-TW": "第二型糖尿病", "ja": "2型糖尿病"}),
    },
}


# [start:expressions]
NAMES = compile("name")
NAME_LANGUAGE = compile(f"text.extension('{LANGUAGE}').value")
NAME_IN_ZH_TW = compile(
    f"name.where(text.extension('{LANGUAGE}').value = 'zh-TW').text"
)
# %lang is an environment variable, passed to evaluate() for each language.
TEXT_IN = compile(
    f"code.text.select(extension('{TRANSLATION}')"
    ".where(extension('lang').value = %lang)"
    ".extension('content').value | $this).first()"
)
ADDRESS = compile("address.text")
LENGTH = compile("address.text.length()")
SUBSTRING = compile("address.text.substring(0, 3)")
INDEX_OF = compile("address.text.indexOf('中正區')")
FIRST_CHARS = compile("address.text.toChars().take(3)")
HAN_ONLY = compile("name.text.where(matches('^[\\u4E00-\\u9FFF]+$'))")
# [end:expressions]


def text(values: List[Any], default: str = "") -> str:
    """A FHIRPath result is a list; show its first item as text."""
    return str(values[0]) if values else default


def main() -> None:
    print("Resource language:", PATIENT["language"])
    for name in NAMES.evaluate(PATIENT):
        lang = text(NAME_LANGUAGE.evaluate(name), "?")
        print(f"  {name['use']:<9}{lang:<7}{name['text']}")
    print("Name in zh-TW:", text(NAME_IN_ZH_TW.evaluate(PATIENT)))

    # [start:translation]
    print("Condition text by language")
    for lang in ["zh-TW", "ja", "ko"]:
        print(f"  {lang:<6}{text(TEXT_IN.evaluate(CONDITION, {'lang': lang}))}")
    # [end:translation]

    print("Address:", text(ADDRESS.evaluate(PATIENT)))
    print("  length():", text(LENGTH.evaluate(PATIENT)))
    print("  substring(0, 3):", text(SUBSTRING.evaluate(PATIENT)))
    print("  indexOf('中正區'):", text(INDEX_OF.evaluate(PATIENT)))
    print("  toChars().take(3):", FIRST_CHARS.evaluate(PATIENT))
    print("  names in Han characters only:", HAN_ONLY.evaluate(PATIENT))


if __name__ == "__main__":
    main()
