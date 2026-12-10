# _*_ coding: utf-8 _*_
"""Deprecated: use ``fhirpath.utils.Proxy``.

This module will be removed in the next major release.
"""

import warnings

from fhirpath.utils import Proxy  # noqa: F401

warnings.warn(
    "fhirpath.thirdparty.peewee is deprecated and will be removed in the next major "
    "release; use fhirpath.utils.Proxy instead.",
    DeprecationWarning,
    stacklevel=2,
)
