# _*_ coding: utf-8 _*_
"""Deprecated: use ``fhirpath.utils.Proxy`` and ``types.MappingProxyType``.

This package will be removed in the next major release.
"""

import warnings

__all__ = ["ImmutableDict", "Proxy"]

# Explicitly define exported names so `__all__` entries exist at module scope.
# Actual objects are resolved lazily in `__getattr__`.
ImmutableDict = None
Proxy = None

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
