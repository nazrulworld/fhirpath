"""Work with text in more than one language with the fluent API.

FHIR marks the language of a whole resource with ``language``, of one element with
the ``language`` extension, and carries translations of a string in the
``translation`` extension. FHIRPath string functions count characters, not bytes,
so they work the same on Chinese, Japanese or accented text.

The same program written with expression strings is ``multilingual.py``; both print
the same output.

FHIR release: R4. Backend: none (FHIRPath only). Install: ``fhirpath``.
"""

from typing import Any, Dict

from fhirpath import FHIRPath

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


# Synthetic data.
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


def main() -> None:
    patient = FHIRPath(PATIENT)
    condition = FHIRPath(CONDITION)

    # [start:language]
    print("Resource language:", patient.language.first_value())
    for name in patient.name.each():
        lang = name.text.extension(LANGUAGE).value.first_value("?")
        print(f"  {name.use.first_value():<9}{lang:<7}{name.text.first_value()}")
    chinese = patient.name.where(f"text.extension('{LANGUAGE}').value = 'zh-TW'").text
    print("Name in zh-TW:", chinese.first_value())
    # [end:language]

    # [start:translation]
    print("Condition text by language")
    for lang in ["zh-TW", "ja", "ko"]:
        text = condition.code.text.select(
            f"extension('{TRANSLATION}')"
            f".where(extension('lang').value = '{lang}')"
            ".extension('content').value"
            " | $this"  # fall back to the original text
        ).first()
        print(f"  {lang:<6}{text.first_value()}")
    # [end:translation]

    # [start:strings]
    address = patient.address.text
    print("Address:", address.first_value())
    print("  length():", address.length().first_value())
    print("  substring(0, 3):", address.substring(0, 3).first_value())
    print("  indexOf('中正區'):", address.indexOf("中正區").first_value())
    print("  toChars().take(3):", address.toChars().take(3).to_list())
    han_only = patient.name.text.where("matches('^[\\u4E00-\\u9FFF]+$')")
    print("  names in Han characters only:", han_only.to_list())
    # [end:strings]


if __name__ == "__main__":
    main()
