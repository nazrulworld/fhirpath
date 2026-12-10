# _*_ coding: utf-8 _*_
import enum
import operator
from typing import Any

__author__ = "Md Nazrul Islam <email2nazrul@gmail.com>"


class FHIR_VERSION(enum.Enum):
    """Release:str : Version:str"""

    DEFAULT = "R4B"
    STU3 = "3.0.2"
    R4 = "4.0.1"
    R4B = "4.3.0"
    DSTU2 = "1.0.2"
    R5 = "5.0.0"

    @staticmethod
    def normalize(item):
        """ """
        if item == FHIR_VERSION.DEFAULT:
            item = getattr(FHIR_VERSION, item.value)
        return item

    def models_package(self) -> str:
        """``fhir.resources`` (8.x) package holding this release's models.

        fhir.resources 8 ships R5 (the package root), R4B and STU3. R4 resources are
        served by the R4B models (R4B only adds a few elements); DSTU2 is unsupported.
        """
        release = FHIR_VERSION.normalize(self)
        if release == FHIR_VERSION.R5:
            return "fhir.resources"
        if release in (FHIR_VERSION.R4, FHIR_VERSION.R4B):
            return "fhir.resources.R4B"
        if release == FHIR_VERSION.STU3:
            return "fhir.resources.STU3"
        raise LookupError(
            f"FHIR release {release.name} is not supported by fhir.resources"
        )


@enum.unique
class SortOrderType(enum.Enum):
    """ """

    ASC = "asc"
    DESC = "desc"


@enum.unique
class MatchType(enum.Enum):
    """ """

    ANY = "ANY"
    ALL = "ALL"
    ONE = "ONE"
    NONE = "NONE"


@enum.unique
class TermMatchType(enum.Enum):
    """ """

    EXACT = "EXACT"
    STARTWITH = "STARTWITH"
    ENDWITH = "ENDWITH"
    FULLTEXT = "FULLTEXT"


@enum.unique
class GroupType(enum.Enum):
    DECOUPLED = "DECOUPLED"
    COUPLED = "COUPLED"


@enum.unique
class WhereConstraintType(enum.Enum):
    """ """

    # normal key, value conditional
    T1 = "T1"
    # constraint certain FHIR Resource type
    T2 = "T2"
    # complex constraint with subpath
    T3 = "T3"


@enum.unique
class EngineQueryType(enum.Enum):
    """ " """

    DDL = "DDL"
    DML = "DML"
    COUNT = "COUNT"


@enum.unique
class TotalMode(enum.Enum):
    """How a search reports ``Bundle.total`` (FHIR ``_total``).

    https://hl7.org/fhir/R4/search.html#total

    * ``ACCURATE``: the exact number of matches (default).
    * ``ESTIMATE``: an approximate number, computed without counting every match.
    * ``NONE``: no total is reported.
    """

    ACCURATE = "accurate"
    ESTIMATE = "estimate"
    NONE = "none"

    @classmethod
    def from_param(cls, value: str) -> "TotalMode":
        """``TotalMode`` for a ``_total`` search parameter value.

        :raises ValueError: when ``value`` is not ``accurate``, ``estimate`` or
            ``none``.
        """
        try:
            return cls(value)
        except ValueError:
            raise ValueError(
                f"'_total' must be one of accurate, estimate, none; got {value!r}"
            ) from None


def sa(a: Any, b: Any) -> Any:
    """starts-after
    the value for the parameter in the resource starts after the provided value
    the range of the search value does not overlap with the range of the target value,
    and the range above the search value contains the range of the target value
    """
    pass


def eb(a: Any, b: Any) -> Any:
    """ends-before
    the value for the parameter in the resource ends before the provided value
    the range of the search value does overlap not with the range of the target
    value, and the range below the search value contains the range of the target value
    """


def ap(a: Any, b: Any) -> Any:
    """approximately
    the value for the parameter in the resource is approximately the same
    to the provided value. Note that the recommended value for the approximation
    is 10% of the stated value (or for a date, 10% of the gap between now and the date),
    but systems may choose other values where appropriate
    """


@enum.unique
class OPERATOR(enum.Enum):
    """ """

    # built-in
    eq = operator.eq
    ne = operator.ne
    le = operator.le
    lt = operator.lt
    ge = operator.ge
    gt = operator.gt
    pos = operator.pos
    neg = operator.neg
    contains = operator.contains
    concat = operator.concat
    sub = operator.sub
    xor = operator.xor
    or_ = operator.or_
    and_ = operator.and_
    not_ = operator.not_
    # custom (FHIR)
    ap = ap
    sa = sa
    eb = eb
