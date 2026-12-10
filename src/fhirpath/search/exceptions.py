# _*_ coding: utf-8 _*_
from zope.interface import Invalid

__author__ = "Md Nazrul Islam<email2nazrul@gmail.com>"


class ConstraintNotSatisfied(Invalid):
    """ """


class ValidationError(ConstraintNotSatisfied):
    """ """


class ConfigurationError(ValidationError):
    """The search backend is not usable as configured: unsupported server
    version, database encoding, missing privilege, unknown resource table..."""


class MultipleResultsFound(Invalid):
    """ """


class SearchTimeoutError(Invalid):
    """A search was cancelled because it exceeded the configured statement
    timeout."""


class NoResultFound(Invalid):
    """ """
