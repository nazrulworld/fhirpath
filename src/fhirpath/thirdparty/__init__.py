# _*_ coding: utf-8 _*_
"""Deprecated: use ``fhirpath.utils.Proxy`` and ``types.MappingProxyType``.

This package will be removed in the next major release.
"""

import warnings
from typing import TYPE_CHECKING

__all__ = ["ImmutableDict", "Proxy"]

if TYPE_CHECKING:
    # Declares the exported names for static analysis (type checkers, CodeQL's
    # "explicit export is not defined"). They must NOT exist at run time: module
    # ``__getattr__`` is only called for missing names, and it is what emits the
    # DeprecationWarning and returns the real object.
    from fhirpath.utils import Proxy

    from .werkzeug import ImmutableDict

_REPLACEMENTS = {
    "Proxy": "fhirpath.utils.Proxy",
    "ImmutableDict": "types.MappingProxyType",
}


def __getattr__(name):
    if name not in _REPLACEMENTS:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    warnings.warn(
        f"fhirpath.thirdparty.{name} is deprecated and will be removed in the next "
        f"major release; use {_REPLACEMENTS[name]} instead.",
        DeprecationWarning,
        stacklevel=2,
    )
    if name == "Proxy":
        from fhirpath.utils import Proxy

        return Proxy
    from .werkzeug import ImmutableDict

    return ImmutableDict
