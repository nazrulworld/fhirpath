# _*_ coding: utf-8 _*_
from typing import Any

from zope.interface import implementer

from fhirpath.search.interfaces import IConnection, IDialect

__author__ = "Md Nazrul Islam <email2nazrul@gmail.com>"


@implementer(IDialect)
class DialectBase(object):
    """ """

    def __init__(self, connection=None):
        """ """
        self._connection = connection and IConnection(connection) or None

    def bind(self, connection):
        """ """
        self._connection = IConnection(connection)

    def compile(self, query: Any, *args: Any, **kwargs: Any) -> Any:
        """Compile ``query`` into the backend's native query.

        Each dialect takes the backend-specific arguments it needs (index-name and
        mapping callbacks for Elasticsearch, table and search-path callbacks plus
        the search configuration for PostgreSQL).

        :param query: the FQL :class:`~fhirpath.search.query.Query` to compile.
        :return: the backend query.
        :raises NotImplementedError: always; dialects override this method.
        """
        raise NotImplementedError

    def pre_compile(self, query):
        """xxx: validation placeholder"""
        pass

    @staticmethod
    def is_fhir_primitive_type(klass):
        """ """
        if klass is bool:
            return True
        else:
            return klass.is_primitive()
