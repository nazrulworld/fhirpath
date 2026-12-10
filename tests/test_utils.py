"""Tests for fhirpath.utils.Proxy and the proxy helpers."""

from types import MappingProxyType

import pytest

from fhirpath.search.query import Query
from fhirpath.search.types import FhirString, PrimitiveDataTypes
from fhirpath.utils import Proxy, proxy, unwrap_proxy


class _Target:
    value = 1

    def __enter__(self):
        return "entered"

    def __exit__(self, *exc_info):
        return False


def test_proxy_forwards_attributes_and_blocks_setattr() -> None:
    target = _Target()
    p = proxy(target)
    assert isinstance(p, Proxy)
    assert p.value == 1
    assert unwrap_proxy(p) is target
    with pytest.raises(AttributeError, match="Cannot set attribute"):
        p.value = 2
    with p as entered:
        assert entered == "entered"


def test_uninitialized_proxy_raises() -> None:
    p = Proxy()
    with pytest.raises(AttributeError, match="uninitialized"):
        p.value
    with pytest.raises(AttributeError, match="uninitialized"):
        with p:
            pass


def test_initialize_returns_proxy_and_runs_callbacks() -> None:
    seen: list[_Target] = []
    p = Proxy()
    p.attach_callback(seen.append)
    target = _Target()
    assert p.initialize(target) is p
    assert seen == [target]


def test_query_dunder_proxy_returns_proxy() -> None:
    """Regression: Query.__proxy__ returned None (initialize() had no return)."""
    query = Query.__new__(Query)
    p = query.__proxy__()
    assert isinstance(p, Proxy)
    assert unwrap_proxy(p) is query


def test_primitive_data_types_is_read_only() -> None:
    assert isinstance(PrimitiveDataTypes, MappingProxyType)
    assert PrimitiveDataTypes[FhirString.__visit_name__] is FhirString
    with pytest.raises(TypeError):
        PrimitiveDataTypes["x"] = FhirString  # type: ignore[index]


@pytest.mark.parametrize(
    "name, replacement",
    [("Proxy", "fhirpath.utils.Proxy"), ("ImmutableDict", "types.MappingProxyType")],
)
def test_thirdparty_names_are_deprecated(name: str, replacement: str) -> None:
    import fhirpath.thirdparty

    with pytest.warns(DeprecationWarning, match=replacement):
        obj = getattr(fhirpath.thirdparty, name)
    # A module-level placeholder (e.g. ``Proxy = None``) would bypass the module
    # ``__getattr__``: no warning and the wrong object.
    if name == "Proxy":
        assert obj is Proxy
    else:
        from fhirpath.thirdparty.werkzeug import ImmutableDict

        assert obj is ImmutableDict


@pytest.mark.parametrize(
    "module, replacement",
    [
        ("fhirpath.thirdparty.peewee", "fhirpath.utils.Proxy"),
        ("fhirpath.thirdparty.werkzeug", "types.MappingProxyType"),
    ],
)
def test_thirdparty_modules_are_deprecated(
    module: str, replacement: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    import importlib
    import sys

    monkeypatch.delitem(sys.modules, module, raising=False)
    with pytest.warns(DeprecationWarning, match=replacement):
        importlib.import_module(module)
