# _*_ coding: utf-8 _*_
import datetime
import inspect
import os
import pkgutil
import re
import sys
import time
from importlib import import_module, metadata
from types import ModuleType
from typing import (
    TYPE_CHECKING,
    Any,
    Dict,
    Match,
    Optional,
    Pattern,
    Text,
    Type,
)

from .enums import FHIR_VERSION
from .json import json_dumps, json_loads  # noqa: F401

if TYPE_CHECKING:
    from fhir_core.fhirabstractmodel import FHIRAbstractModel

__author__ = "Md Nazrul Islam <email2nazrul@gmail.com>"

LOCAL_TIMEZONE: Optional[datetime.timezone] = None


def fallback_callable(*args, **kwargs):
    """Always return None"""
    return None


def _reraise(tp, value, tb=None):
    if value is None:
        value = tp
    if value.__traceback__ is not tb:
        raise value.with_traceback(tb)
    raise value


def reraise(klass, msg=None, callback=None, **kw):
    """Reraise custom exception class"""
    if not issubclass(klass, Exception):
        raise RuntimeError(f"Class ``{klass}`` must be derived from Exception class.")
    t, v, tb = sys.exc_info()
    msg = msg or str(v)
    try:
        instance = klass(msg, **kw)
        if callable(callback):
            instance = callback(instance)

        _reraise(instance, None, tb)
    finally:
        del t, v, tb


def force_str(value: Any, allow_non_str: bool = True) -> Text:
    """ """
    if isinstance(value, bytes):
        return value.decode("utf8", "strict")

    if not isinstance(value, str) and allow_non_str:
        value = str(value)
    return value


def force_bytes(
    string: Text, encoding: Text = "utf8", errors: Text = "strict"
) -> bytes:

    if isinstance(string, bytes):
        if encoding == "utf8":
            return string
        else:
            return string.decode("utf8", errors).encode(encoding, errors)

    if not isinstance(string, str):
        string = str(string)

    return string.encode(encoding, errors)


def import_string(dotted_path: Text) -> type:
    """Shameless hack from django utils, please don't mind!"""
    module_path: Text
    class_name: Text
    try:
        module_path, class_name = dotted_path.rsplit(".", 1)
    except ValueError, AttributeError:
        msg = f"{dotted_path} doesnt look like a module path"
        return reraise(ImportError, msg)

    module: ModuleType = import_module(module_path)
    cls: type
    try:
        cls = getattr(module, class_name)
    except AttributeError:
        msg = f'Module "{module_path}" does not define a "{class_name}" attribute/class'
        return reraise(ImportError, msg)
    return cls


def lookup_all_fhir_domain_resource_classes(
    fhir_release: FHIR_VERSION = FHIR_VERSION.DEFAULT,
) -> Dict[str, str]:
    """Resource type name -> dotted class path of every DomainResource of a release."""
    container: Dict[str, str] = {}
    pkg = FHIR_VERSION.normalize(fhir_release).models_package()
    prime_module_type: ModuleType = import_module(pkg)

    for _importer, module_name, ispkg in pkgutil.walk_packages(
        prime_module_type.__path__,  # type: ignore
        prime_module_type.__name__ + ".",
        onerror=lambda x: None,
    ):
        if ispkg or (len(pkg.split(".")) + 1) < len(module_name.split(".")):
            continue

        module_type: ModuleType = import_module(module_name)

        for klass_name, _klass in inspect.getmembers(module_type, inspect.isclass):
            if inspect.getmro(_klass)[1].__name__ != "DomainResource":
                continue

            container[klass_name] = f"{_klass.__module__}.{klass_name}"
    return container


def lookup_fhir_class(
    resource_type: Text, fhir_release: FHIR_VERSION = FHIR_VERSION.DEFAULT
) -> Type["FHIRAbstractModel"]:  # noqa: E999
    """``fhir.resources`` model class of ``resource_type`` for a FHIR release."""
    package = FHIR_VERSION.normalize(fhir_release).models_package()
    factory = import_string(package + ".get_fhir_model_class")
    try:
        return factory(resource_type)
    except KeyError, ValueError:
        raise LookupError(f"{resource_type} is not a valid FHIR class")


def lookup_fhir_class_path(
    resource_type: Text,
    cache: bool = True,
    fhir_release: FHIR_VERSION = FHIR_VERSION.DEFAULT,
) -> Optional[Text]:  # noqa: E999
    """Dotted path of the ``fhir.resources`` model class, ``None`` if unknown.

    Example::

        >>> from fhirpath.utils import lookup_fhir_class_path
        >>> from fhirpath.enums import FHIR_VERSION
        >>> lookup_fhir_class_path('Patient', fhir_release=FHIR_VERSION.R4)
        'fhir.resources.R4B.patient.Patient'
        >>> lookup_fhir_class_path('FakeResource') is None
        True

    ``cache`` is kept for backwards compatibility; the model registry is cached.
    """
    try:
        klass = lookup_fhir_class(resource_type, fhir_release)
    except LookupError:
        return None
    return f"{klass.__module__}.{klass.__name__}"


CONTAINS_PY_PACKAGE: Pattern = re.compile(
    r"^\${(?P<package_name>[0-9a-z._]+)}", re.IGNORECASE
)


def expand_path(path_: Text) -> Text:
    """Path normalizer
    Supports:
    1. Home Path expander
    2. Package path discovery"""

    pkg_matched: Optional[Match[Text]] = CONTAINS_PY_PACKAGE.match(path_)
    if path_.startswith("~"):
        real_path = os.path.expanduser(path_)

    elif pkg_matched is not None:
        replacement = pkg_matched.group(0)
        package_name = pkg_matched.group("package_name")

        try:
            # the directory the distribution is installed in (site-packages)
            location = str(metadata.distribution(package_name).locate_file(""))
            real_path = path_.replace(replacement, location)
        except metadata.PackageNotFoundError:
            msg = "Invalid package `{0}`! as provided in {1}".format(
                package_name, path_
            )
            return reraise(LookupError, msg)

    else:
        real_path = path_

    if real_path.endswith(os.sep):
        real_path = real_path[: -len(os.sep)]

    return real_path


class Proxy:
    """Create a proxy or placeholder for another object.

    Originally adapted from peewee's ``Proxy`` (3.9.4); the target is held as
    a strong reference and attributes cannot be set through the proxy.
    """

    __slots__ = ("obj", "_callbacks")

    def __init__(self):
        self._callbacks = []
        self.initialize(None)

    def initialize(self, obj):
        self.obj = obj
        for callback in self._callbacks:
            callback(obj)
        return self

    def attach_callback(self, callback):
        self._callbacks.append(callback)
        return callback

    def __enter__(self):
        if self.obj is None:
            raise AttributeError("Cannot use uninitialized Proxy.")
        return self.obj.__enter__()

    def __exit__(self, *exc_info):
        if self.obj is None:
            raise AttributeError("Cannot use uninitialized Proxy.")
        return self.obj.__exit__(*exc_info)

    def __getattr__(self, attr):
        if self.obj is None:
            raise AttributeError("Cannot use uninitialized Proxy.")
        return getattr(self.obj, attr)

    def __setattr__(self, attr, value):
        if attr not in self.__slots__:
            raise AttributeError("Cannot set attribute on proxy.")
        return super().__setattr__(attr, value)


def proxy(obj):
    """Making proxy of any object"""
    try:
        return obj.__proxy__()
    except AttributeError:
        # trying to make ourself
        p_obj = Proxy()
        p_obj.initialize(obj)
        return p_obj


def unwrap_proxy(proxy_obj):
    """ """
    assert isinstance(proxy_obj, Proxy)
    return proxy_obj.obj


def get_local_timezone() -> datetime.timezone:
    if LOCAL_TIMEZONE is not None:
        return LOCAL_TIMEZONE

    is_dst = time.daylight and time.localtime().tm_isdst > 0
    seconds = -(time.altzone if is_dst else time.timezone)
    tz = datetime.timezone(datetime.timedelta(seconds=seconds))
    return tz


def timestamp_utc() -> datetime.datetime:
    """UTC datetime with timezone offset"""
    dt_now = datetime.datetime.utcnow()
    return dt_now.replace(tzinfo=datetime.timezone.utc)


def timestamp_local() -> datetime.datetime:
    """Timezone aware datetime with local timezone offset"""
    return datetime.datetime.now(tz=get_local_timezone())
