# _*_ coding: utf-8 _*_
"""Search path registry: the element paths that get derived date/string rows.

The PostgreSQL counterpart of the Elasticsearch mapping (data-model §4). For each
resource type it lists the element paths reachable from the release's
SearchParameter expressions whose values cannot be searched through the JSON
document index: dates (range semantics) and strings (case/accent folding).
Tokens, references and exact matches are served by jsonb containment and are not
registered.
"""

import functools
from typing import Dict, Iterable, List, Mapping, Optional, Tuple

from fhirpath.enums import FHIR_VERSION

from ...exceptions import ValidationError
from ...utils import PathInfoContext
from .config import PathInfo, PostgresSearchConfig, SearchPathMap, TableRef

__all__ = [
    "DATE_TYPES",
    "SETUP_VERSION",
    "build_search_path_map",
    "column_mapped_paths",
]

# version of the derived-value generator; bump when extraction logic changes so
# that existing installations are told to re-run setup()/backfill()
SETUP_VERSION = 1

DATE_TYPES = frozenset({"date", "dateTime", "instant"})
STRING_TYPES = frozenset({"string"})

# complex types expanded into the leaves the Search layer queries
# (search.py single_valued_*_term)
COMPLEX_LEAVES: Mapping[str, Tuple[Tuple[str, str], ...]] = {
    "Period": (("start", "date"), ("end", "date")),
    "Timing": (("event", "date"),),
    "HumanName": (
        ("text", "string"),
        ("family", "string"),
        ("given", "string"),
        ("prefix", "string"),
        ("suffix", "string"),
    ),
    "Address": (
        ("text", "string"),
        ("city", "string"),
        ("country", "string"),
        ("postalCode", "string"),
        ("state", "string"),
    ),
}


class _ReleaseStub:
    """Minimal engine stand-in for ``SearchContext`` (it only needs the
    release)."""

    def __init__(self, fhir_release: FHIR_VERSION) -> None:
        self.fhir_release = fhir_release

    @classmethod
    def is_async(cls) -> bool:
        return False


def column_mapped_paths(resource_type: str, table: TableRef) -> Dict[str, str]:
    """Element paths stored in table columns (compile rule 0), by path."""
    mapped = {f"{resource_type}.id": table.id_column}
    if table.last_updated_column:
        mapped[f"{resource_type}.meta.lastUpdated"] = table.last_updated_column
    if table.version_column:
        mapped[f"{resource_type}.meta.versionId"] = table.version_column
    return mapped


def _segments(path: str, fhir_release: FHIR_VERSION) -> Tuple[Tuple[str, bool], ...]:
    """``(name, multiple)`` for every segment after the resource type."""
    parts = path.split(".")
    segments: List[Tuple[str, bool]] = []
    for index in range(1, len(parts)):
        prefix = ".".join(parts[: index + 1])
        context = PathInfoContext.context_from_path(prefix, fhir_release)
        if context is None:
            raise ValidationError(
                f"'{prefix}' is not a valid element path for FHIR {fhir_release.name}"
            )
        segments.append((parts[index], bool(context.multiple)))
    return tuple(segments)


def _leaves(
    path: str, type_name: str, param_type: Optional[str]
) -> Iterable[Tuple[str, str]]:
    """``(leaf path, kind)`` pairs to derive for an element of ``type_name``."""
    if type_name in DATE_TYPES:
        yield path, "date"
    elif type_name in STRING_TYPES:
        # only string *parameters* need folding; token/reference parameters on
        # string-typed elements (e.g. Reference.reference) use containment
        if param_type in (None, "string"):
            yield path, "string"
    elif type_name in COMPLEX_LEAVES:
        for child, kind in COMPLEX_LEAVES[type_name]:
            if kind == "date" and param_type in (None, "date"):
                yield f"{path}.{child}", kind
            elif kind == "string" and param_type in (None, "string"):
                yield f"{path}.{child}", kind


def _type_name(path: str, fhir_release: FHIR_VERSION) -> Optional[str]:
    context = PathInfoContext.context_from_path(path, fhir_release)
    return None if context is None else context.type_name


@functools.lru_cache(maxsize=512)
def _search_parameter_paths(
    resource_type: str, fhir_release: FHIR_VERSION
) -> Tuple[Tuple[str, str], ...]:
    """``(leaf path, kind)`` reachable from the release's SearchParameters."""
    # imported lazily: search.py imports the engine package
    from ...search import SearchContext

    context = SearchContext(_ReleaseStub(fhir_release), resource_type)
    definition = context.definitions[0]
    found: Dict[str, str] = {}
    for name in definition:
        search_param = getattr(definition, name)
        if search_param.type not in ("date", "string"):
            continue
        try:
            element_paths = context.resolve_path_contexts(search_param)
        except NotImplementedError, ValidationError:
            # _text/_content, composite, special parameters: not path based
            continue
        for element_path in element_paths:
            if element_path.context is None:
                continue
            type_name = element_path.context.type_name
            for leaf, kind in _leaves(str(element_path), type_name, search_param.type):
                found.setdefault(leaf, kind)
    return tuple(sorted(found.items()))


def build_search_path_map(
    resource_type: str,
    fhir_release: FHIR_VERSION,
    config: Optional[PostgresSearchConfig] = None,
) -> SearchPathMap:
    """Registered paths of ``resource_type`` (data-model §4).

    Column-mapped paths (``<Type>.meta.lastUpdated`` ...) are left out only when
    their ``TableRef`` column is configured; otherwise their value is read from
    the document and derived like any other date.

    :raises ValidationError: when an ``extra_paths`` entry is not a valid
        element path of the release.
    """
    config = config or PostgresSearchConfig()
    fhir_release = FHIR_VERSION.normalize(fhir_release)
    leaves: Dict[str, str] = dict(_search_parameter_paths(resource_type, fhir_release))

    for extra in config.extra_paths.get(resource_type, ()):
        type_name = _type_name(extra, fhir_release)
        if type_name is None:
            raise ValidationError(
                f"extra path '{extra}' is not a valid element path for "
                f"FHIR {fhir_release.name}"
            )
        derived = list(_leaves(extra, type_name, None))
        if not derived:
            raise ValidationError(
                f"extra path '{extra}' has type {type_name}; only date, dateTime, "
                "instant, string, Period, Timing, HumanName and Address paths "
                "can be registered"
            )
        for leaf, kind in derived:
            leaves.setdefault(leaf, kind)

    mapped = column_mapped_paths(resource_type, config.table(resource_type))
    if f"{resource_type}.meta.lastUpdated" not in mapped:
        # no column: _lastUpdated must come from the document's meta
        leaves.setdefault(f"{resource_type}.meta.lastUpdated", "date")

    result: SearchPathMap = {}
    for leaf, kind in sorted(leaves.items()):
        if leaf in mapped:
            continue
        result[leaf] = PathInfo(leaf, kind, _segments(leaf, fhir_release))
    return result
