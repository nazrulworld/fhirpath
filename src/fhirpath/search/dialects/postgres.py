# _*_ coding: utf-8 _*_
"""PostgreSQL dialect: compiles FQL queries to parameterised SQL.

Compile rules: ``specs/002-postgres-search-dialect/contracts/compile-rules.md``.
In short:

* rule 0 - ``id``/``meta.lastUpdated``/``meta.versionId`` stored in columns;
* rules 1-2 - equality on token-like values and same-element (COUPLED) groups:
  ``resource @> %s`` (jsonb containment, GIN ``jsonb_path_ops``);
* rule 2a - COUPLED groups with "element absent" conditions: one jsonpath filter;
* rule 6 - dates: range predicates on trigger-maintained ``<table>__date`` rows;
* rules 7-10 - strings: case/accent-folded prefix (``^@``) and substring (trigram)
  on ``<table>__string`` rows, ``:exact`` by containment;
* rules 12-14 - existence and numbers: ``resource @? %s::jsonpath``.

Every value is a bound parameter. Identifiers come from validated
:class:`TableRef` objects; paths and jsonpath keys come from FHIR definitions and
jsonpath string values are JSON-encoded. The compiler is pure (no I/O).
"""

import dataclasses
import datetime
import decimal
import json
import logging
import re
import zoneinfo
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, TypeAlias

from psycopg import sql
from psycopg.types.json import Jsonb
from psycopg.types.range import Range

from fhirpath.enums import OPERATOR, GroupType, MatchType, SortOrderType, TermMatchType

from ..exceptions import ValidationError
from ..interfaces.fql import (
    IExistsTerm,
    IGroupTerm,
    IInTerm,
    INonFhirTerm,
    ITerm,
)
from ..utils import PathInfoContext
from .base import DialectBase

__author__ = "Md Nazrul Islam <email2nazrul@gmail.com>"

__all__ = ["CompiledQuery", "PostgresDialect", "search_span"]

logger = logging.getLogger("fhirpath.dialects.postgres")

DATE_TYPES = frozenset({"date", "dateTime", "instant"})
NUMBER_TYPES = frozenset({"integer", "decimal", "unsignedInt", "positiveInt"})
TOKEN_TYPES = frozenset(
    {"code", "id", "uri", "url", "canonical", "oid", "uuid", "boolean", "markdown"}
)
SEP = "\x1f"  # must match setup.SEP

# FHIR date/dateTime/instant (https://hl7.org/fhir/R4/datatypes.html#dateTime)
_DATE_RE = re.compile(
    r"^(\d{4})(?:-(\d{2})(?:-(\d{2})(?:T(\d{2}):(\d{2})(?::(\d{2})(\.\d+)?)?"
    r"(Z|[+-]\d{2}:\d{2})?)?)?)?$"
)

Fragment = Tuple[sql.Composable, List[Any]]
_Composed: TypeAlias = sql.Composed  # CompiledQuery has a field named ``sql``


@dataclasses.dataclass(frozen=True)
class CompiledQuery:
    """Output of :meth:`PostgresDialect.compile`.

    :param sql: the search statement (documents, ordered, limited).
    :param params: its parameters.
    :param count_sql: ``count(*)`` of all matches.
    :param count_params: its parameters.
    :param base_sql: unordered, unlimited match statement (``_total=estimate``);
        takes ``count_params``.
    :param limit: page size, or ``None`` (stream everything).
    :param offset: page offset.
    """

    sql: "_Composed"
    params: List[Any]
    count_sql: "_Composed"
    count_params: List[Any]
    base_sql: "_Composed"
    limit: Optional[int]
    offset: int
    resource_types: Tuple[str, ...]

    def as_string(self) -> str:
        """Debug text (parameters are not inlined)."""
        return self.sql.as_string()


# --- values -------------------------------------------------------------------------


def _local(dt: datetime.datetime, zone: zoneinfo.ZoneInfo) -> datetime.datetime:
    return dt.replace(tzinfo=zone)


def _add_months(year: int, month: int, months: int) -> Tuple[int, int]:
    index = year * 12 + (month - 1) + months
    return index // 12, index % 12 + 1


def search_span(
    raw: Any, zone: zoneinfo.ZoneInfo
) -> Tuple[datetime.datetime, datetime.datetime]:
    """Half-open range ``[lo, hi)`` implied by a FHIR date search value.

    The same rules as ``fhirpath_date_span`` in the database (data-model §8
    ``SearchSpan``; https://hl7.org/fhir/R4/search.html#date): the precision of the
    value defines the range; values without a zone are read in ``zone``.

    :raises ValidationError: for a value that is not a FHIR date/dateTime/instant.
    """
    if isinstance(raw, datetime.datetime):
        lo = raw if raw.tzinfo else _local(raw, zone)
        step = datetime.timedelta(microseconds=1 if raw.microsecond else 0, seconds=0)
        if not raw.microsecond:
            step = datetime.timedelta(seconds=1)
        return lo, lo + step
    if isinstance(raw, datetime.date):
        raw = raw.isoformat()
    if not isinstance(raw, str):
        raw = str(raw)
    match = _DATE_RE.match(raw.strip())
    if match is None:
        raise ValidationError(f"{raw!r} is not a valid FHIR date, dateTime or instant")
    year, month, day, hour, minute, second, fraction, tz = match.groups()
    try:
        if hour is None:
            y, m, d = int(year), int(month or 1), int(day or 1)
            lo_local = datetime.datetime(y, m, d)
            if month is None:
                hi_local = datetime.datetime(y + 1, 1, 1)
            elif day is None:
                ny, nm = _add_months(y, m, 1)
                hi_local = datetime.datetime(ny, nm, 1)
            else:
                hi_local = lo_local + datetime.timedelta(days=1)
            return _local(lo_local, zone), _local(hi_local, zone)
        if second is None:
            step = datetime.timedelta(minutes=1)
        elif fraction is None:
            step = datetime.timedelta(seconds=1)
        else:
            step = datetime.timedelta(
                microseconds=10 ** (6 - min(len(fraction) - 1, 6))
            )
        micro = int((fraction or ".0")[1:7].ljust(6, "0"))
        naive = datetime.datetime(
            int(year),
            int(month),
            int(day),
            int(hour),
            int(minute),
            int(second or 0),
            micro,
        )
    except ValueError as exc:
        raise ValidationError(f"{raw!r} is not a valid FHIR date: {exc}") from None
    if tz is None:
        lo = _local(naive, zone)
    elif tz == "Z":
        lo = naive.replace(tzinfo=datetime.timezone.utc)
    else:
        sign = 1 if tz[0] == "+" else -1
        offset = datetime.timedelta(hours=int(tz[1:3]), minutes=int(tz[4:6]))
        lo = naive.replace(tzinfo=datetime.timezone(sign * offset))
    return lo, lo + step


def _json_value(value: Any) -> Any:
    """Python value of a term as it appears in FHIR JSON."""
    if isinstance(value, decimal.Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, (datetime.datetime, datetime.date, datetime.time)):
        return value.isoformat()
    return value


def _jsonpath_key(name: str) -> str:
    return '."' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _jsonpath_literal(value: Any) -> str:
    """A jsonpath literal: JSON encoding is valid jsonpath syntax and keeps
    user values from changing the path (https://www.postgresql.org/docs/18/
    functions-json.html#FUNCTIONS-SQLJSON-PATH)."""
    value = _json_value(value)
    if isinstance(value, bool) or value is None:
        return json.dumps(value)
    if isinstance(value, (int, float)):
        return repr(value)
    return json.dumps(str(value), ensure_ascii=False)


def _deep_merge(left: Any, right: Any) -> Any:
    """Merge two containment documents built for the same element."""
    if isinstance(left, dict) and isinstance(right, dict):
        merged = dict(left)
        for key, value in right.items():
            merged[key] = _deep_merge(merged[key], value) if key in merged else value
        return merged
    if (
        isinstance(left, list)
        and isinstance(right, list)
        and len(left) == 1
        and len(right) == 1
    ):
        return [_deep_merge(left[0], right[0])]
    if left == right:
        return left
    raise _NotMergeable()


class _NotMergeable(Exception):
    pass


# --- compiler -------------------------------------------------------------------------


@dataclasses.dataclass
class _TypeContext:
    resource_type: str
    table: Any  # TableRef
    mapping: Dict[str, Any]  # SearchPathMap
    config: Any  # PostgresSearchConfig
    fhir_release: Any


class _Compiler:
    """Compiles the WHERE clause, sort keys and document of one resource table."""

    def __init__(self, ctx: _TypeContext) -> None:
        self.ctx = ctx
        self.table = ctx.table
        self.doc = sql.SQL("r.{}").format(sql.Identifier(ctx.table.document_column))
        self.zone = zoneinfo.ZoneInfo(ctx.config.default_zone)

    # -- path helpers -------------------------------------------------------------

    def rel(self, path: str) -> str:
        """Path relative to the resource root (``Patient.name.given`` ->
        ``name.given``); works for ``Resource.*`` paths too."""
        return path.split(".", 1)[1] if "." in path else ""

    def full(self, path: str) -> str:
        """Path rooted at this table's resource type."""
        rel = self.rel(path)
        return f"{self.ctx.resource_type}.{rel}" if rel else self.ctx.resource_type

    def column_for(self, path: str) -> Optional[str]:
        rel = self.rel(path)
        if rel == "id":
            return self.table.id_column
        if rel == "meta.lastUpdated":
            return self.table.last_updated_column
        if rel == "meta.versionId":
            return self.table.version_column
        return None

    def registered(self, path: str, kind: str) -> Optional[Any]:
        info = self.ctx.mapping.get(self.full(path))
        if info is not None and info.kind == kind:
            return info
        return None

    def segments(self, path: str) -> List[Tuple[str, bool]]:
        """``(name, multiple)`` of each segment after the root."""
        info = self.ctx.mapping.get(self.full(path))
        if info is not None:
            return list(info.segments)
        parts = path.split(".")
        result = []
        for index in range(1, len(parts)):
            prefix = ".".join(parts[: index + 1])
            context = PathInfoContext.context_from_path(prefix, self.ctx.fhir_release)
            multiple = bool(context.multiple) if context is not None else False
            result.append((parts[index], multiple))
        return result

    def containment(self, path: str, value: Any) -> Any:
        """Containment document matching ``value`` at ``path`` (rule 1)."""
        segments = self.segments(path)
        if not segments:
            raise NotImplementedError(f"cannot search the resource root {path}")
        node: Any = _json_value(value)
        for name, multiple in reversed(segments):
            node = {name: [node] if multiple else node}
            # an object nested in an array element is wrapped above
        return node

    def jsonpath(self, path: str) -> str:
        """Lax jsonpath of ``path`` (arrays are unwrapped automatically)."""
        return "$" + "".join(_jsonpath_key(name) for name, _ in self.segments(path))

    # -- entry points ---------------------------------------------------------------

    def where(self, terms: Sequence[Any]) -> Fragment:
        parts: List[sql.Composable] = []
        params: List[Any] = []
        deleted = self.table.deleted_predicate
        if self.ctx.config.exclude_deleted and deleted:
            parts.append(sql.SQL("({})").format(sql.SQL(deleted)))
        for term in terms:
            fragment, fragment_params = self.term(term)
            parts.append(fragment)
            params.extend(fragment_params)
        if not parts:
            return sql.SQL("TRUE"), []
        return sql.SQL(" AND ").join(parts), params

    def document(self) -> sql.Composable:
        """Served resource (data-model §1 "Returned document"): fhirbase keeps
        ``id``, ``resourceType`` and ``meta`` outside the stored JSON."""
        extra: List[sql.Composable] = [
            sql.SQL("'resourceType', {}").format(sql.Literal(self.ctx.resource_type)),
            sql.SQL("'id', r.{}").format(sql.Identifier(self.table.id_column)),
        ]
        meta: List[sql.Composable] = []
        if self.table.last_updated_column:
            meta.append(
                sql.SQL("'lastUpdated', r.{}").format(
                    sql.Identifier(self.table.last_updated_column)
                )
            )
        if self.table.version_column:
            meta.append(
                sql.SQL("'versionId', r.{}::text").format(
                    sql.Identifier(self.table.version_column)
                )
            )
        if meta:
            extra.append(
                sql.SQL(
                    "'meta', coalesce({doc} -> 'meta', '{{}}'::jsonb) "
                    "|| jsonb_build_object({meta})"
                ).format(doc=self.doc, meta=sql.SQL(", ").join(meta))
            )
        return sql.SQL("({doc} || jsonb_build_object({extra}))").format(
            doc=self.doc, extra=sql.SQL(", ").join(extra)
        )

    # -- terms ------------------------------------------------------------------------

    def term(self, term: Any) -> Fragment:
        if IGroupTerm.providedBy(term):
            return self.group(term)
        if IInTerm.providedBy(term):
            alternatives = [self.term(t) for t in term]
            fragment, params = self._join(" OR ", alternatives)
            return self._unary(term.unary_operator, fragment, params)
        if IExistsTerm.providedBy(term):
            return self.exists(term)
        if INonFhirTerm.providedBy(term):
            return self.non_fhir(term)
        if ITerm.providedBy(term):
            fragment, params = self.single(term)
            return self._unary(term.unary_operator, fragment, params)
        raise NotImplementedError(f"unsupported FQL term {term!r}")

    @staticmethod
    def _join(separator: str, fragments: Sequence[Fragment]) -> Fragment:
        if not fragments:
            return sql.SQL("FALSE" if separator.strip() == "OR" else "TRUE"), []
        params: List[Any] = []
        for _, fragment_params in fragments:
            params.extend(fragment_params)
        joined = sql.SQL(separator).join(fragment for fragment, _ in fragments)
        return sql.SQL("({})").format(joined), params

    @staticmethod
    def _unary(operator: Any, fragment: sql.Composable, params: List[Any]) -> Fragment:
        if operator == OPERATOR.neg:
            return sql.SQL("NOT {}").format(fragment), params
        return fragment, params

    # -- groups ---------------------------------------------------------------------------

    def group(self, group: Any) -> Fragment:
        if group.type == GroupType.COUPLED:
            fragment, params = self.coupled(group)
            if group.match_operator == MatchType.NONE:
                return sql.SQL("NOT {}").format(fragment), params
            return fragment, params
        ids = self._id_alternatives(group)
        if ids is not None and group.match_operator in (MatchType.ANY, None):
            # include/revinclude follow-ups: many ids, one index lookup
            return (
                sql.SQL("r.{} = ANY(%s)").format(sql.Identifier(self.table.id_column)),
                [ids],
            )
        children = [self.term(t) for t in group.terms]
        if group.match_operator == MatchType.ALL:
            return self._join(" AND ", children)
        if group.match_operator == MatchType.NONE:
            fragment, params = self._join(" OR ", children)
            return sql.SQL("NOT {}").format(fragment), params
        return self._join(" OR ", children)

    def _id_alternatives(self, group: Any) -> Optional[List[str]]:
        """Ids of an OR group made only of ``<Type>.id == value`` terms."""
        ids: List[str] = []
        for t in group.terms:
            if (
                IGroupTerm.providedBy(t)
                or IExistsTerm.providedBy(t)
                or not ITerm.providedBy(t)
                or IInTerm.providedBy(t)
                or t.comparison_operator != OPERATOR.eq
                or t.unary_operator == OPERATOR.neg
                or self.rel(str(t.path)) != "id"
            ):
                return None
            ids.append(str(t.get_real_value()))
        return ids or None

    def coupled(self, group: Any) -> Fragment:
        """Same-element groups (rules 2, 2a, 11)."""
        terms = list(group.terms)
        # rule 2: every term is an equality served by containment
        if all(self._containable(t) for t in terms):
            try:
                document: Any = None
                for t in terms:
                    part = self.containment(str(t.path), t.get_real_value())
                    document = part if document is None else _deep_merge(document, part)
                return sql.SQL("({} @> %s)").format(self.doc), [Jsonb(document)]
            except _NotMergeable:
                pass
        # rule 2a: equalities plus "element (not) present" conditions
        if group.path is not None and all(
            self._containable(t) or IExistsTerm.providedBy(t) for t in terms
        ):
            return self.jsonpath_filter(group, terms)
        # rule 11: derived date leaves of the same element occurrence
        if all(
            ITerm.providedBy(t)
            and not IExistsTerm.providedBy(t)
            and self._derived_date(t)
            for t in terms
        ):
            return self.coupled_dates(group, terms)
        logger.debug(
            "COUPLED group on %s compiled as AND (no same-element guarantee)",
            group.path,
        )
        return self._join(" AND ", [self.term(t) for t in terms])

    def _containable(self, term: Any) -> bool:
        if IExistsTerm.providedBy(term) or IGroupTerm.providedBy(term):
            return False
        if not ITerm.providedBy(term) or IInTerm.providedBy(term):
            return False
        if term.unary_operator == OPERATOR.neg:
            return False
        if term.comparison_operator != OPERATOR.eq:
            return False
        path = str(term.path)
        if self.column_for(path):
            return False
        type_name = term.path.context.type_name
        if type_name in TOKEN_TYPES:
            return True
        if type_name == "string":
            # unregistered string leaves belong to token parameters
            # (Identifier.value, Coding.display...): exact containment
            return (
                term.match_type == TermMatchType.EXACT
                or self._is_reference(term)
                or self.registered(path, "string") is None
            )
        return False

    def _derived_date(self, term: Any) -> bool:
        return (
            term.path.context.type_name in DATE_TYPES
            and self.registered(str(term.path), "date") is not None
            and self.column_for(str(term.path)) is None
        )

    def jsonpath_filter(self, group: Any, terms: Sequence[Any]) -> Fragment:
        """Rule 2a: ``$.group.path ? (@.a == "x" && !exists(@.b))``."""
        base = str(group.path)
        conditions = []
        for t in terms:
            path = str(t.path)
            if path == base and IExistsTerm.providedBy(t):
                if t.unary_operator == OPERATOR.neg:
                    raise NotImplementedError(
                        f"'{base} is absent' cannot be combined with conditions on it"
                    )
                # implied: the filter only visits existing elements
                continue
            if not path.startswith(base + "."):
                raise NotImplementedError(f"{path} is not inside group path {base}")
            rel = path[len(base) + 1 :]  # noqa: E203
            accessor = "@" + "".join(_jsonpath_key(n) for n in rel.split("."))
            if IExistsTerm.providedBy(t):
                condition = f"exists({accessor})"
                if t.unary_operator == OPERATOR.neg:
                    condition = f"!{condition}"
            else:
                condition = f"{accessor} == {_jsonpath_literal(t.get_real_value())}"
            conditions.append(condition)
        if not conditions:
            return sql.SQL("({} @? %s::jsonpath)").format(self.doc), [
                self.jsonpath(base)
            ]
        expression = f"{self.jsonpath(base)} ? ({' && '.join(conditions)})"
        return sql.SQL("({} @? %s::jsonpath)").format(self.doc), [expression]

    # -- single terms --------------------------------------------------------------------

    def single(self, term: Any) -> Fragment:
        path = str(term.path)
        column = self.column_for(path)
        if column is not None:
            return self.column_term(term, column)
        type_name = term.path.context.type_name
        operator = term.comparison_operator
        if type_name in DATE_TYPES:
            return self.date_term(term)
        if self._is_reference(term):
            return self.reference_term(term)
        if type_name == "string":
            return self.string_term(term)
        if type_name in TOKEN_TYPES:
            return self.token_term(term)
        if type_name in NUMBER_TYPES:
            return self.number_term(term)
        raise NotImplementedError(
            f"cannot search {path} ({type_name}) with operator {operator}"
        )

    def _is_reference(self, term: Any) -> bool:
        path = str(term.path)
        if not path.endswith(".reference"):
            return False
        parent = path.rsplit(".", 1)[0]
        context = PathInfoContext.context_from_path(parent, self.ctx.fhir_release)
        return context is not None and context.type_name == "Reference"

    def column_term(self, term: Any, column: str) -> Fragment:
        """Rule 0: ``id`` / ``meta.lastUpdated`` / ``meta.versionId`` columns."""
        ident = sql.SQL("r.{}").format(sql.Identifier(column))
        operator = term.comparison_operator
        if self.rel(str(term.path)) == "meta.lastUpdated":
            lo, hi = search_span(term.value.raw, self.zone)
            predicates = {
                OPERATOR.eq: ("({c} >= %s AND {c} < %s)", [lo, hi]),
                OPERATOR.ne: ("NOT ({c} >= %s AND {c} < %s)", [lo, hi]),
                OPERATOR.gt: ("{c} >= %s", [hi]),
                OPERATOR.sa: ("{c} >= %s", [hi]),
                OPERATOR.lt: ("{c} < %s", [lo]),
                OPERATOR.eb: ("{c} < %s", [lo]),
                OPERATOR.ge: ("{c} >= %s", [lo]),
                OPERATOR.le: ("{c} < %s", [hi]),
            }
            if operator not in predicates:
                raise NotImplementedError(f"_lastUpdated does not support {operator}")
            template, params = predicates[operator]
            return sql.SQL(template).format(c=ident), list(params)
        value = str(term.get_real_value())
        if operator == OPERATOR.eq:
            return sql.SQL("{} = %s").format(ident), [value]
        if operator == OPERATOR.ne:
            return sql.SQL("{} <> %s").format(ident), [value]
        raise NotImplementedError(f"{term.path} does not support {operator}")

    def token_term(self, term: Any) -> Fragment:
        """Rule 1: exact token equality through containment."""
        path = str(term.path)
        operator = term.comparison_operator
        value = term.get_real_value()
        if operator == OPERATOR.eq:
            return (
                sql.SQL("({} @> %s)").format(self.doc),
                [Jsonb(self.containment(path, value))],
            )
        if operator == OPERATOR.ne:
            return (
                sql.SQL("NOT ({} @> %s)").format(self.doc),
                [Jsonb(self.containment(path, value))],
            )
        if operator == OPERATOR.sa:  # uri :below, ES prefix
            expression = (
                f"{self.jsonpath(path)} ? (@ starts with {_jsonpath_literal(value)})"
            )
            return sql.SQL("({} @? %s::jsonpath)").format(self.doc), [expression]
        raise NotImplementedError(f"token {path} does not support {operator}")

    def reference_term(self, term: Any) -> Fragment:
        """References: ``Type/id`` and absolute URLs (FR-007,
        https://hl7.org/fhir/R4/search.html#reference)."""
        path = str(term.path)
        value = str(term.get_real_value())
        if term.comparison_operator not in (OPERATOR.eq, OPERATOR.ne):
            raise NotImplementedError(
                f"reference {path} does not support {term.comparison_operator}"
            )
        alternatives: List[str] = [value]
        tail = re.search(
            r"([A-Z][A-Za-z]+/[A-Za-z0-9\-.]{1,64})(/_history/[^/]+)?$", value
        )
        if "://" in value and tail:
            alternatives.append(tail.group(1))
        if "/" in value or "://" in value:
            fragments = [
                (
                    sql.SQL("({} @> %s)").format(self.doc),
                    [Jsonb(self.containment(path, alternative))],
                )
                for alternative in dict.fromkeys(alternatives)
            ]
            fragment, params = self._join(" OR ", fragments)
        else:
            # bare id without a target type: any "<Type>/<id>" (not index-served)
            expression = (
                f"{self.jsonpath(path)} ? (@ like_regex "
                f"{json.dumps('(^|/)[A-Z][A-Za-z]+/' + re.escape(value) + '$')})"
            )
            fragment, params = sql.SQL("({} @? %s::jsonpath)").format(self.doc), [
                expression
            ]
        if term.comparison_operator == OPERATOR.ne:
            return sql.SQL("NOT {}").format(fragment), params
        return fragment, params

    def string_term(self, term: Any) -> Fragment:
        """Rules 7-10 (https://hl7.org/fhir/R4/search.html#string)."""
        path = str(term.path)
        operator = term.comparison_operator
        value = str(term.get_real_value())
        params: List[Any]
        if term.match_type == TermMatchType.EXACT:
            fragment = sql.SQL("({} @> %s)").format(self.doc)
            params = [Jsonb(self.containment(path, value))]
            if operator == OPERATOR.ne:
                return sql.SQL("NOT {}").format(fragment), params
            if operator == OPERATOR.eq:
                return fragment, params
            raise NotImplementedError(f":exact on {path} does not support {operator}")
        info = self.registered(path, "string")
        if info is None:
            if operator in (OPERATOR.eq, OPERATOR.ne):
                # a token parameter on a string element (Identifier.value,
                # ContactPoint.value...): exact match through containment
                return self.token_term(term)
            raise NotImplementedError(
                f"path not registered for string search: {self.full(path)}; add it "
                "to PostgresSearchConfig.extra_paths and re-run setup()"
            )
        derived = sql.Identifier(self.table.schema, self.table.derived_table("string"))
        fold = sql.Identifier(self.ctx.config.schema, "fhirpath_fold")
        escape = sql.Identifier(self.ctx.config.schema, "fhirpath_like_escape")
        key = info.path
        if operator in (OPERATOR.eq, OPERATOR.ne, OPERATOR.sa):
            condition = sql.SQL("s.skey ^@ (%s || {fold}(%s))").format(fold=fold)
            params = [key + SEP, value]
        elif operator == OPERATOR.contains:
            condition = sql.SQL(
                "s.skey LIKE (%s || {escape}({fold}(%s)) || '%%') ESCAPE '\\'"
            ).format(escape=escape, fold=fold)
            params = [key + SEP + "%", value]
        elif operator == OPERATOR.eb:
            condition = sql.SQL(
                "s.skey LIKE (%s || {escape}({fold}(%s))) ESCAPE '\\'"
            ).format(escape=escape, fold=fold)
            params = [key + SEP + "%", value]
        else:
            raise NotImplementedError(f"string {path} does not support {operator}")
        fragment = sql.SQL(
            "EXISTS (SELECT 1 FROM {derived} s WHERE s.resource_id = r.{id} AND {cond})"
        ).format(
            derived=derived, id=sql.Identifier(self.table.id_column), cond=condition
        )
        if operator == OPERATOR.ne:
            return sql.SQL("NOT {}").format(fragment), params
        return fragment, params

    def date_term(self, term: Any) -> Fragment:
        """Rule 6 (https://hl7.org/fhir/R4/search.html#date)."""
        path = str(term.path)
        info = self.registered(path, "date")
        if info is None:
            raise NotImplementedError(
                f"path not registered for date search: {self.full(path)}; add it to "
                "PostgresSearchConfig.extra_paths and re-run setup()"
            )
        condition, params = self.span_predicate("d.span", term)
        fragment = sql.SQL(
            "EXISTS (SELECT 1 FROM {derived} d WHERE d.resource_id = r.{id} "
            "AND d.path = %s AND {cond})"
        ).format(
            derived=sql.Identifier(self.table.schema, self.table.derived_table("date")),
            id=sql.Identifier(self.table.id_column),
            cond=condition,
        )
        return fragment, [info.path, *params]

    def span_predicate(self, column: str, term: Any) -> Fragment:
        lo, hi = search_span(term.value.raw, self.zone)
        span = Range(lo, hi, "[)")
        operator = term.comparison_operator
        c = sql.SQL(column)
        if operator == OPERATOR.eq:
            return sql.SQL("{c} <@ %s").format(c=c), [span]
        if operator == OPERATOR.ne:
            return sql.SQL("NOT ({c} <@ %s)").format(c=c), [span]
        if operator == OPERATOR.gt:
            return sql.SQL("{c} && %s").format(c=c), [Range(hi, None, "[)")]
        if operator == OPERATOR.lt:
            return sql.SQL("{c} && %s").format(c=c), [Range(None, lo, "[)")]
        if operator == OPERATOR.ge:
            return sql.SQL("({c} && %s OR {c} <@ %s)").format(c=c), [
                Range(hi, None, "[)"),
                span,
            ]
        if operator == OPERATOR.le:
            return sql.SQL("({c} && %s OR {c} <@ %s)").format(c=c), [
                Range(None, lo, "[)"),
                span,
            ]
        if operator == OPERATOR.sa:
            return sql.SQL("{c} >> %s").format(c=c), [span]
        if operator == OPERATOR.eb:
            return sql.SQL("{c} << %s").format(c=c), [span]
        raise NotImplementedError(f"date search does not support {operator}")

    def coupled_dates(self, group: Any, terms: Sequence[Any]) -> Fragment:
        """Rule 11: derived date leaves of the same element occurrence."""
        group_path = str(group.path) if group.path is not None else ""
        depth = (
            sum(1 for _, multiple in self.segments(group_path) if multiple)
            if group_path
            else 0
        )
        if depth == 0:
            return self._join(" AND ", [self.term(t) for t in terms])
        derived = sql.Identifier(self.table.schema, self.table.derived_table("date"))
        joins: List[sql.Composable] = []
        conditions: List[sql.Composable] = []
        params: List[Any] = []
        for index, t in enumerate(terms):
            alias = sql.Identifier(f"d{index}")
            info = self.registered(str(t.path), "date")
            assert info is not None  # checked by _derived_date
            condition, condition_params = self.span_predicate(f"d{index}.span", t)
            if index == 0:
                conditions.append(
                    sql.SQL("{a}.resource_id = r.{id}").format(
                        a=alias, id=sql.Identifier(self.table.id_column)
                    )
                )
            else:
                joins.append(
                    sql.SQL(
                        "JOIN {derived} {a} ON {a}.resource_id = d0.resource_id "
                        "AND {a}.ord[1:{k}] = d0.ord[1:{k}]"
                    ).format(derived=derived, a=alias, k=sql.Literal(depth))
                )
            conditions.append(sql.SQL("{a}.path = %s").format(a=alias))
            params.append(info.path)
            conditions.append(condition)
            params.extend(condition_params)
        fragment = sql.SQL(
            "EXISTS (SELECT 1 FROM {derived} d0 {joins} WHERE {cond})"
        ).format(
            derived=derived,
            joins=sql.SQL(" ").join(joins),
            cond=sql.SQL(" AND ").join(conditions),
        )
        return fragment, params

    def number_term(self, term: Any) -> Fragment:
        """Rule 14: numeric comparison through jsonpath."""
        path = str(term.path)
        symbols = {
            OPERATOR.eq: "==",
            OPERATOR.ne: "!=",
            OPERATOR.gt: ">",
            OPERATOR.lt: "<",
            OPERATOR.ge: ">=",
            OPERATOR.le: "<=",
        }
        operator = term.comparison_operator
        if operator not in symbols:
            raise NotImplementedError(f"number {path} does not support {operator}")
        value = term.get_real_value()
        if isinstance(value, bool) or not isinstance(
            value, (int, float, decimal.Decimal)
        ):
            raise ValidationError(f"{value!r} is not a number for {path}")
        literal = _jsonpath_literal(value)
        expression = f"{self.jsonpath(path)} ? (@ {symbols[operator]} {literal})"
        return sql.SQL("({} @? %s::jsonpath)").format(self.doc), [expression]

    def exists(self, term: Any) -> Fragment:
        """Rules 12-13 (``:missing``)."""
        path = str(term.path)
        column = self.column_for(path)
        if column is not None:
            fragment: sql.Composable = sql.SQL("(r.{} IS NOT NULL)").format(
                sql.Identifier(column)
            )
            params: List[Any] = []
        else:
            fragment = sql.SQL("({} @? %s::jsonpath)").format(self.doc)
            params = [self.jsonpath(path)]
        return self._unary(term.unary_operator, fragment, params)

    def non_fhir(self, term: Any) -> Fragment:
        """Rule 16: non-FHIR paths (``id``, ``_id``, document paths)."""
        name = str(term.path)
        operator = term.comparison_operator
        value = term.get_real_value()
        if name in ("id", "_id"):
            ident = sql.SQL("r.{}").format(sql.Identifier(self.table.id_column))
        else:
            ident = sql.SQL("({} #>> %s::text[])").format(self.doc)
        params: List[Any] = [] if name in ("id", "_id") else [name.split(".")]
        symbols = {OPERATOR.eq: "=", OPERATOR.ne: "<>"}
        if operator not in symbols:
            raise NotImplementedError(
                f"non-FHIR term {name} does not support {operator}"
            )
        fragment = sql.SQL("{} {} %s").format(ident, sql.SQL(symbols[operator]))
        return self._unary(term.unary_operator, fragment, [*params, str(value)])

    # -- sorting ---------------------------------------------------------------------------

    def sort_key(self, sort_term: Any) -> Fragment:
        """Sort expression of one ``SortTerm`` (research R11)."""
        path = str(sort_term.path)
        descending = sort_term.order == SortOrderType.DESC
        column = self.column_for(path)
        if column is not None:
            return sql.SQL("r.{}").format(sql.Identifier(column)), []
        id_ = sql.Identifier(self.table.id_column)
        date_info = self.registered(path, "date")
        if date_info is not None:
            expression = "max(upper(d.span))" if descending else "min(lower(d.span))"
            return (
                sql.SQL(
                    "(SELECT {e} FROM {t} d WHERE d.resource_id = r.{id} AND d.path = %s)"
                ).format(
                    e=sql.SQL(expression),
                    t=sql.Identifier(
                        self.table.schema, self.table.derived_table("date")
                    ),
                    id=id_,
                ),
                [date_info.path],
            )
        string_info = self.registered(path, "string")
        if string_info is not None:
            expression = "max(s.skey)" if descending else "min(s.skey)"
            return (
                sql.SQL(
                    "(SELECT {e} FROM {t} s WHERE s.resource_id = r.{id} AND s.path = %s)"
                ).format(
                    e=sql.SQL(expression),
                    t=sql.Identifier(
                        self.table.schema, self.table.derived_table("string")
                    ),
                    id=id_,
                ),
                [string_info.path],
            )
        segments = [name for name, _ in self.segments(path)]
        return sql.SQL("({} #>> %s::text[])").format(self.doc), [segments]


class PostgresDialect(DialectBase):
    """Compiles FQL :class:`~fhirpath.search.query.Query` objects to SQL."""

    def compile(
        self,
        query: Any,
        get_table: Callable[[str], Any],
        get_mapping: Callable[[str], Dict[str, Any]],
        config: Any = None,
        all_resource_types: Optional[Sequence[str]] = None,
    ) -> CompiledQuery:
        """Compile ``query``.

        :param get_table: ``resource_type -> TableRef``.
        :param get_mapping: ``resource_type -> SearchPathMap``.
        :param config: the ``PostgresSearchConfig``.
        :param all_resource_types: tables to search when the query has no FROM
            (search across all resource types).
        :raises ValidationError: page beyond ``config.max_result_window``.
        """
        if config is None:
            raise ValidationError("PostgresDialect.compile requires a config object")

        resource_types = [entry[0] for entry in query.get_from()]
        if not resource_types:
            if not all_resource_types:
                raise ValidationError(
                    "searching all resource types needs the list of installed types"
                )
            resource_types = list(all_resource_types)

        limit_clause = query.get_limit()
        limit = None if limit_clause.empty else int(limit_clause.limit)
        offset = int(limit_clause.offset or 0)
        if limit is not None and offset + limit > config.max_result_window:
            raise ValidationError(
                f"the requested page (offset {offset} + count {limit}) exceeds "
                f"max_result_window={config.max_result_window}; narrow the search"
            )

        branches: List[Tuple[sql.Composable, List[Any]]] = []
        count_branches: List[Tuple[sql.Composable, List[Any]]] = []
        base_branches: List[Tuple[sql.Composable, List[Any]]] = []
        sort_terms = list(query.get_sort())
        single = len(resource_types) == 1
        for resource_type in resource_types:
            ctx = _TypeContext(
                resource_type,
                get_table(resource_type),
                get_mapping(resource_type),
                config,
                query.fhir_release,
            )
            compiler = _Compiler(ctx)
            terms = [
                t
                for t in query.get_where()
                if INonFhirTerm.providedBy(t) or self._applies(t, resource_type, single)
            ]
            where, where_params = compiler.where(terms)
            table = sql.Identifier(ctx.table.schema, ctx.table.table)
            keys = [compiler.sort_key(s) for s in sort_terms]
            key_params: List[Any] = []
            for _, sort_params in keys:
                key_params.extend(sort_params)
            columns = [sql.SQL("{} AS doc").format(compiler.document())]
            columns += [
                sql.SQL("{} AS {}").format(expr, sql.Identifier(f"s{i}"))
                for i, (expr, _) in enumerate(keys)
            ]
            columns.append(
                sql.SQL("r.{} AS rid").format(sql.Identifier(ctx.table.id_column))
            )
            columns.append(sql.SQL("{} AS rtype").format(sql.Literal(resource_type)))
            branches.append(
                (
                    sql.SQL("SELECT {cols} FROM {table} r WHERE {where}").format(
                        cols=sql.SQL(", ").join(columns), table=table, where=where
                    ),
                    [*key_params, *where_params],
                )
            )
            count_branches.append(
                (
                    sql.SQL("(SELECT count(*) FROM {table} r WHERE {where})").format(
                        table=table, where=where
                    ),
                    list(where_params),
                )
            )
            base_branches.append(
                (
                    sql.SQL("SELECT 1 FROM {table} r WHERE {where}").format(
                        table=table, where=where
                    ),
                    list(where_params),
                )
            )

        order: List[sql.Composable] = []
        for index, sort_term in enumerate(sort_terms):
            direction = "DESC" if sort_term.order == SortOrderType.DESC else "ASC"
            order.append(
                sql.SQL("{} {} NULLS LAST").format(
                    sql.Identifier(f"s{index}"), sql.SQL(direction)
                )
            )
        last = (
            "DESC"
            if sort_terms and sort_terms[0].order == SortOrderType.DESC
            else "ASC"
        )
        if not single:
            order.append(sql.SQL("rtype {}").format(sql.SQL(last)))
        order.append(sql.SQL("rid {}").format(sql.SQL(last)))

        params: List[Any] = []
        for _, branch_params in branches:
            params.extend(branch_params)
        union = sql.SQL(" UNION ALL ").join(b for b, _ in branches)
        statement = sql.SQL("SELECT u.doc FROM ({union}) AS u ORDER BY {order}").format(
            union=union, order=sql.SQL(", ").join(order)
        )
        if limit is not None:
            statement = sql.SQL("{} LIMIT %s OFFSET %s").format(statement)
            params.extend([limit, offset])

        count_params: List[Any] = []
        for _, branch_params in count_branches:
            count_params.extend(branch_params)
        count_sql = sql.SQL("SELECT {}").format(
            sql.SQL(" + ").join(b for b, _ in count_branches)
        )
        base_sql = sql.SQL(" UNION ALL ").join(b for b, _ in base_branches)

        return CompiledQuery(
            sql=statement,
            params=params,
            count_sql=count_sql,
            count_params=count_params,
            base_sql=base_sql,
            limit=limit,
            offset=offset,
            resource_types=tuple(resource_types),
        )

    @staticmethod
    def _applies(term: Any, resource_type: str, single: bool) -> bool:
        """Whether a FHIR term targets ``resource_type`` (as in the ES dialect)."""
        if single:
            return True
        path = term.path if not IGroupTerm.providedBy(term) else term.path
        if path is None:
            return True
        root = str(path).split(".", 1)[0]
        return root in (resource_type, "Resource")
