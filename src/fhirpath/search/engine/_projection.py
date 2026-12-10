# _*_ coding: utf-8 _*_
"""Result projection shared by the search engines.

FQL ``select()`` paths (``Organization.name``, ``Organization.telecom[0]``,
``Organization.address.Skip(0).Take(0).line[0]``, ``...name.count()``) are
evaluated against a resource document; ``_elements``/``_summary`` keep only some
top-level elements.
"""

import re
from typing import Any, Iterable, List, Optional, Sequence

from ..exceptions import ValidationError

__all__ = [
    "CONTAINS_FUNCTION",
    "CONTAINS_INDEX",
    "CONTAINS_INDEX_OR_FUNCTION",
    "extract_values",
    "filter_elements",
    "navigate_indexed_path",
    "traverse_for_value",
]

CONTAINS_INDEX_OR_FUNCTION = re.compile(r"[a-z09_]+(\[[0-9]+\])|(\([0-9]*\))$", re.I)
CONTAINS_INDEX = re.compile(r"[a-z09_]+\[[0-9]+\]$", re.I)
CONTAINS_FUNCTION = re.compile(r"[a-z09_]+\([0-9]*\)$", re.I)


def navigate_indexed_path(source: dict, path_: str) -> Any:
    """``source["name"][i]`` for ``path_ = "name[i]"`` (``None`` when absent)."""
    parts = path_.split("[")
    p_ = parts[0]
    index = int(parts[1][:-1])
    value = source.get(p_, None)
    if value is None:
        return value

    try:
        return value[index]
    except IndexError:
        return None


def traverse_for_value(source: Any, path_: str) -> Any:
    """Value of one path segment, which may carry an index or a function
    (``count()``, ``first()``, ``last()``, ``Skip(n)``, ``Take(n)``)."""
    if isinstance(source, dict):
        # xxx: validate path, not blindly sending None
        if CONTAINS_INDEX_OR_FUNCTION.search(path_) and CONTAINS_FUNCTION.match(path_):
            raise ValidationError(
                f"Invalid path {path_} has been supllied!"
                "Path cannot contain function if source type is dict"
            )
        if CONTAINS_INDEX.match(path_):
            return navigate_indexed_path(source, path_)
        if path_ == "*":
            # TODO check if we can have other keys than resource
            return source[list(source.keys())[0]]

        return source.get(path_, None)

    elif isinstance(source, list):
        if not CONTAINS_FUNCTION.match(path_):
            raise ValidationError(
                f"Invalid path {path_} has been supllied!"
                "Path should contain function if source type is list"
            )
        parts = path_.split("(")
        func_name = parts[0]
        index = None
        if len(parts[1]) > 1:
            index = int(parts[1][:-1])
        if func_name == "count":
            return len(source)
        elif func_name == "first":
            return source[0]
        elif func_name == "last":
            return source[-1]
        elif func_name == "Skip":
            new_order = list()
            for idx, no in enumerate(source):
                if idx == index:
                    continue
                new_order.append(no)
            return new_order
        elif func_name == "Take":
            try:
                return source[index]  # type: ignore[index]
            except IndexError:
                return None
        else:
            raise NotImplementedError
    elif isinstance(source, (bytes, str)):
        if not CONTAINS_FUNCTION.match(path_):
            raise ValidationError(
                f"Invalid path {path_} has been supplied!"
                "Path should contain function if source type is list"
            )
        parts = path_.split("(")
        func_name = parts[0]
        if func_name == "count":
            return len(source)
        else:
            raise NotImplementedError

    else:
        raise NotImplementedError


def extract_values(document: dict, dotted_paths: Iterable[str]) -> List[Any]:
    """One value per path; paths are relative to ``document``
    (``name.count()``, ``address.Skip(0).Take(0).line[0]``)."""
    values: List[Any] = []
    for fullpath in dotted_paths:
        source: Any = document
        for path_ in fullpath.split("."):
            source = traverse_for_value(source, path_)
            if source is None:
                break
        values.append(source)
    return values


def filter_elements(
    document: dict, elements: Sequence[str], mandatory: Optional[Sequence[str]] = None
) -> dict:
    """``document`` reduced to the listed top-level elements (``_elements``)."""
    keep = set(mandatory or ("resourceType", "id"))
    keep.update(element.split(".", 1)[0] for element in elements)
    return {key: value for key, value in document.items() if key in keep}
