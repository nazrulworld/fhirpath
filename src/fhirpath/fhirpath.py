# -*- coding: utf-8 -*-
"""Fluent Python API over the FHIRPath engine (:mod:`fhirpath.core`).

>>> fp = FHIRPath(patient)
>>> fp.Patient.name.where("use = 'official'").given.first().to_list()
['Peter']
>>> fp.name.given.count().to_list()
[3]
>>> (fp.birthDate < datetime.date(2000, 1, 1)).to_list()
[True]

* Attribute access navigates elements (``fp.name.given``); use ``fp["class"]``
  for element names that are Python keywords or clash with this class' API.
* Calling an attribute invokes the FHIRPath function of that name on the
  collection (``fp.name.count()``); ``is_``/``as_``/``not_`` stand for the
  keyword-named functions ``is``/``as``/``not``.
* Arguments of lambda-like functions (``where``, ``select``, ``exists``,
  ``all``, ``repeat``, ``sort``, ``iif``, …) and type arguments (``ofType``,
  ``is``, ``as``) are FHIRPath expression strings, evaluated per item.
  Any other argument is a value: Python values become FHIRPath literals, a
  :class:`FHIRPath` passes its collection, and :class:`Expr` marks an
  expression explicitly (``fp.name.given.combine(Expr("name.family"))``).
* Python operators build FHIRPath operators: ``==``, ``!=``, ``<``, ``<=``,
  ``>``, ``>=``, ``+``, ``-``, ``*``, ``/``, ``//`` (``div``), ``%`` (``mod``),
  ``|`` (union) and ``~`` (``not()``); ``and_``, ``or_``, ``xor``, ``implies``,
  ``equivalent``, ``not_equivalent`` and ``in_`` are methods.
* Every step returns a new, immutable :class:`FHIRPath`; results come out with
  :meth:`FHIRPath.to_list` (plain values, as :func:`fhirpath.core.evaluate`
  returns them), iteration, ``len()``, ``bool()``, :meth:`FHIRPath.each`,
  :meth:`FHIRPath.scalar` or :meth:`FHIRPath.first_value`.
* :data:`P_` is an *unbound* chain, not tied to a resource. It builds
  expressions (``fp.name.where(P_.use == "official")``) and reusable rules
  (``P_.name.exists().compile()``, ``rule.bind(resource)``).
"""

import datetime
import secrets
from decimal import Decimal
from typing import Any, Dict, Iterator, List, Optional, Tuple, cast

from .core import ast
from .core.context import Environment, EvalContext
from .core.element import _ENGINE, CompiledExpression
from .core.evaluation import EvaluationError
from .core.functions import FUNCTIONS
from .core.model import Node, class_fields
from .core.parser import parse
from .core.types import FPDate, FPDateTime, FPTime, Long, Quantity
from .core.unparse import unparse
from .core.values import to_output

__author__ = "Md Nazrul Islam <email2nazrul@gmail.com>"

__all__ = ["FHIRPath", "Expr", "P_"]

#: function name -> argument positions given as FHIRPath expression strings
#: (``None`` = every argument)
_EXPRESSION_ARGS: Dict[str, Optional[Tuple[int, ...]]] = {
    "where": None,
    "select": None,
    "exists": None,
    "all": None,
    "repeat": None,
    "repeatAll": None,
    "sort": None,
    "iif": None,
    "coalesce": None,
    "aggregate": (0,),
    "trace": (1,),
    "defineVariable": (1,),
    "ofType": None,
    "is": None,
    "as": None,
}
_KEYWORD_FUNCTIONS = {"is_": "is", "as_": "as", "not_": "not"}
_UNBOUND = (
    "an unbound FHIRPath has no value: bind it to a resource with .bind(resource) "
    "or compile it with .compile()"
)

Bindings = Dict[str, List[Any]]


class Expr:
    """Marks a string argument as a FHIRPath expression rather than a String value."""

    __slots__ = ("text",)

    def __init__(self, text: str):
        self.text = text

    def __repr__(self):
        return "Expr(%r)" % self.text


class _Origin:
    """How a bound chain's root was created (identity marks one root)."""

    __slots__ = ("resource", "variables", "options")

    def __init__(self, resource: Any, variables: Any, options: Dict[str, Any]):
        self.resource = resource
        self.variables = variables
        self.options = options


class FHIRPath:
    """An immutable FHIRPath collection bound to a resource and evaluation context.

    Every object also records the chain that produced it as an expression tree,
    relative to its root: :meth:`to_fhirpath` shows it, :meth:`compile` turns it
    into a :class:`~fhirpath.core.CompiledExpression` and :meth:`bind` runs it
    against another resource. :data:`P_` is a chain without a resource.
    """

    __slots__ = (
        "_items",
        "_ctx",
        "_parent",
        "_name",
        "_root",
        "_tree",
        "_bindings",
        "_origin",
    )
    # set through object.__setattr__ in _init(); declared so that attribute access
    # does not resolve through __getattr__ (navigation)
    _items: Optional[List[Any]]  # None: pending navigation, or unbound
    _ctx: Optional[EvalContext]  # None: unbound
    _parent: Optional["FHIRPath"]
    _name: Optional[str]  # element name of a pending navigation (callable)
    _root: bool
    _tree: Optional[ast.Node]  # None for a root
    _bindings: Bindings  # hidden variables the tree refers to (never mutated)
    _origin: Optional[_Origin]

    def __init__(
        self,
        resource: Any = None,
        variables: Optional[Dict[str, Any]] = None,
        *,
        resolver=None,
        terminology=None,
        tracer=None,
        now=None,
        strict: bool = False,
    ):
        options = {
            "resolver": resolver,
            "terminology": terminology,
            "tracer": tracer,
            "now": now,
            "strict": strict,
        }
        if isinstance(resource, FHIRPath):
            if variables is not None or any(options.values()):
                raise TypeError(
                    "FHIRPath(FHIRPath) copies a chain; pass variables and options "
                    "to .bind() instead"
                )
            if resource._ctx is None:
                raise TypeError("cannot copy an unbound FHIRPath; use .bind(resource)")
            for name in self.__slots__:
                object.__setattr__(self, name, getattr(resource, name))
            return
        root = _ENGINE.root_collection(resource)
        env = Environment(
            now=now, resolver=resolver, tracer=tracer, terminology=terminology
        )
        ctx = EvalContext(
            this=root, variables=_ENGINE.initial_variables(root, variables), env=env
        )
        self._init(
            root, ctx, None, None, True, None, {}, _Origin(resource, variables, options)
        )

    @classmethod
    def _unbound(cls) -> "FHIRPath":
        instance = cls.__new__(cls)
        instance._init(None, None, None, None, True, None, {}, None)
        return instance

    # ------------------------------------------------------------ internals
    def _init(self, items, ctx, parent, name, root, tree, bindings, origin):
        object.__setattr__(self, "_items", items)
        object.__setattr__(self, "_ctx", ctx)
        object.__setattr__(self, "_parent", parent)
        object.__setattr__(self, "_name", name)
        object.__setattr__(self, "_root", root)
        object.__setattr__(self, "_tree", tree)
        object.__setattr__(self, "_bindings", bindings)
        object.__setattr__(self, "_origin", origin)

    def _derive(
        self,
        items: Optional[List[Any]],
        ctx: Optional[EvalContext],
        tree: ast.Node,
        bindings: Bindings,
        parent: Optional["FHIRPath"] = None,
        name: Optional[str] = None,
    ) -> "FHIRPath":
        instance = type(self).__new__(type(self))
        instance._init(items, ctx, parent, name, False, tree, bindings, self._origin)
        return instance

    @property
    def _bound(self) -> bool:
        return self._ctx is not None

    def _base(self) -> ast.Node:
        """The tree as an operand or the input of an indexer (``$this`` at the root)."""
        return ast.This() if self._tree is None else self._tree

    def _then(self, step: ast.Node) -> ast.Node:
        """The tree followed by an invocation step."""
        return step if self._tree is None else ast.Invocation(self._tree, step)

    def _focus(self, expression: ast.Node) -> ast.Node:
        """``expression`` evaluated with this collection as its input."""
        return expression if self._tree is None else ast.Focus(self._tree, expression)

    def _merged(self, extra: Bindings) -> Bindings:
        return {**self._bindings, **extra} if extra else self._bindings

    def _context(self) -> EvalContext:
        if self._ctx is None:
            raise TypeError(_UNBOUND)
        return self._ctx

    def _collection(self) -> List[Any]:
        self._context()  # unbound -> TypeError
        if self._items is None:  # pending navigation, computed on first use
            # a pending navigation always has a parent and an element name
            parent = cast(FHIRPath, self._parent)
            name = cast(str, self._name)
            items = parent._collection()
            if cast(_Origin, self._origin).options.get("strict"):
                _check_element(items, name, parent._root, self._tree)
            items = _ENGINE.navigate(items, name, term=parent._root)
            object.__setattr__(self, "_items", items)
            return items
        return self._items

    def _annotate(self, exc: EvaluationError, tree: Optional[ast.Node]) -> None:
        if not exc.expression and tree is not None:
            exc.expression = unparse(tree)

    def __setattr__(self, key, value):
        raise TypeError("FHIRPath objects are immutable")

    def __delattr__(self, key):
        raise TypeError("FHIRPath objects are immutable")

    # ----------------------------------------------------------- navigation
    def __getattr__(self, name: str) -> "FHIRPath":
        if name.startswith("_") and name not in _KEYWORD_FUNCTIONS:
            raise AttributeError(name)
        return self._navigate(name)

    def _navigate(self, name: str) -> "FHIRPath":
        # navigation is lazy: calling the result invokes a function instead
        return self._derive(
            None, self._ctx, self._then(ast.Member(name)), self._bindings, self, name
        )

    def __getitem__(self, key):
        if isinstance(key, str):
            return self._navigate(key)
        if isinstance(key, slice):
            return self._slice(key)
        if isinstance(key, bool) or not isinstance(key, int):
            raise TypeError("index must be an int, slice or element name")
        return self._index(key)

    def _index(self, index: int) -> "FHIRPath":
        if index >= 0:
            tree: ast.Node = ast.Indexer(self._base(), ast.Literal(index))
        elif index == -1:
            tree = self._then(ast.Function("last"))
        else:
            tree = self._focus(ast.Indexer(ast.This(), _count_minus(-index)))
        if not self._bound:
            return self._derive(None, None, tree, self._bindings)
        items = self._collection()
        # Python semantics, negative indexes included; out of range -> empty
        picked = [items[index]] if -len(items) <= index < len(items) else []
        return self._derive(picked, self._ctx, tree, self._bindings)

    def _slice(self, key: slice) -> "FHIRPath":
        if key.step not in (None, 1):
            raise ValueError("FHIRPath slices do not support a step")
        for bound in (key.start, key.stop):
            if bound is not None and (
                isinstance(bound, bool) or not isinstance(bound, int)
            ):
                raise TypeError("slice bounds must be ints")
        # take() before skip(): out-of-range bounds then clamp as in Python
        steps: List[ast.Node] = []
        if key.stop is not None:
            steps.append(ast.Function("take", (_position(key.stop),)))
        if key.start:
            steps.append(ast.Function("skip", (_position(key.start),)))
        if not steps:
            tree = self._base()
        elif any(b is not None and b < 0 for b in (key.start, key.stop)):
            # count() must count this collection: evaluate the steps on it
            chain = steps[0]
            for step in steps[1:]:
                chain = ast.Invocation(chain, step)
            tree = self._focus(chain)
        else:
            tree = self._then(steps[0])
            for step in steps[1:]:
                tree = ast.Invocation(tree, step)
        if not self._bound:
            return self._derive(None, None, tree, self._bindings)
        return self._derive(self._collection()[key], self._ctx, tree, self._bindings)

    # ------------------------------------------------------------ functions
    def __call__(self, *args: Any) -> "FHIRPath":
        if self._name is None:
            raise TypeError(
                "only functions can be called, e.g. FHIRPath(r).name.count()"
            )
        name = _KEYWORD_FUNCTIONS.get(self._name, self._name)
        if name not in FUNCTIONS:
            raise AttributeError("unknown FHIRPath function %r" % name)
        parent = cast(FHIRPath, self._parent)
        step_bindings: Bindings = {}
        if name == "sort":
            # keys carry 'asc'/'desc', which only the sort() grammar rule accepts
            function = ast.Function(
                "sort", tuple(_sort_argument(a, step_bindings) for a in args)
            )
        else:
            positions = _EXPRESSION_ARGS.get(name, ())
            function = ast.Function(
                name,
                tuple(
                    parent._argument(
                        arg, positions is None or i in positions, step_bindings
                    )
                    for i, arg in enumerate(args)
                ),
            )
        tree = parent._then(function)
        bindings = parent._merged(step_bindings)
        if not parent._bound:
            return self._derive(None, None, tree, bindings)
        ctx = parent._context()
        if step_bindings:
            ctx = ctx.derive(variables={**ctx.variables, **step_bindings})
        try:
            items, ctx = _ENGINE.invoke(
                function, parent._collection(), ctx, term=parent._root
            )
        except EvaluationError as exc:
            self._annotate(exc, tree)
            raise
        if step_bindings:
            ctx = ctx.derive(
                variables={
                    k: v for k, v in ctx.variables.items() if k not in step_bindings
                }
            )
        return self._derive(items, ctx, tree, bindings)

    def _argument(self, arg: Any, as_expression: bool, bindings: Bindings) -> ast.Node:
        """AST node for a function argument or operand of this chain."""
        if isinstance(arg, Expr):
            return parse(arg.text)
        if isinstance(arg, FHIRPath):
            if not arg._bound or (not as_expression and arg._origin is self._origin):
                # an expression: unbound, or from the same root (re-evaluated there)
                bindings.update(arg._bindings)
                return arg._base()
            name = _hidden_name()
            bindings[name] = list(arg._collection())
            return ast.ExternalConstant(name)
        if isinstance(arg, str) and as_expression:
            return parse(arg)
        literal = _literal(arg)
        if literal is not None:
            return literal
        # anything else (a list, a resource) is passed as a hidden variable
        name = _hidden_name()
        values = arg if isinstance(arg, (list, tuple)) else [arg]
        bindings[name] = _ENGINE.initial_variables([], {name: list(values)})[name]
        return ast.ExternalConstant(name)

    def evaluate(
        self, expression: str, variables: Optional[Dict[str, Any]] = None
    ) -> "FHIRPath":
        """Evaluate an expression with this collection as its input (``$this``).

        ``variables`` are available as ``%name`` in the expression.
        """
        node = parse(expression)
        step_bindings: Bindings = {}
        if variables:
            wrapped = _ENGINE.initial_variables([], variables)
            step_bindings = {name: wrapped[name] for name in variables}
        tree = self._focus(node)
        bindings = self._merged(step_bindings)
        if not self._bound:
            return self._derive(None, None, tree, bindings)
        outer = self._context()
        ctx = outer.derive(
            this=list(self._collection()),
            index=None,
            variables={**outer.variables, **step_bindings},
        )
        try:
            items, inner = _ENGINE.chain(node, ctx)
        except EvaluationError as exc:
            self._annotate(exc, tree)
            raise
        variables_after = dict(inner.variables)
        for name in step_bindings:  # the variables are scoped to the expression
            if name in outer.variables:
                variables_after[name] = outer.variables[name]
            else:
                variables_after.pop(name, None)
        ctx = inner.derive(
            this=outer.this, index=outer.index, variables=variables_after
        )
        return self._derive(items, ctx, tree, bindings)

    # ------------------------------------------------------------ operators
    def _operator(self, op: str, other: Any, reflected: bool = False) -> "FHIRPath":
        step_bindings: Bindings = {}
        operand = self._argument(other, False, step_bindings)
        left, right = (operand, self._base()) if reflected else (self._base(), operand)
        tree = ast.Binary(op, left, right)
        bindings = self._merged(step_bindings)
        if not self._bound:
            return self._derive(None, None, tree, bindings)
        # evaluate on this chain's collection, passed as a hidden variable
        ctx = self._context()
        own = _hidden_name()
        mine: ast.Node = ast.ExternalConstant(own)
        node = (
            ast.Binary(op, operand, mine)
            if reflected
            else ast.Binary(op, mine, operand)
        )
        scope = ctx.derive(
            variables={**ctx.variables, **step_bindings, own: list(self._collection())}
        )
        try:
            items = _ENGINE.evaluate(node, scope)
        except EvaluationError as exc:
            self._annotate(exc, tree)
            raise
        # an operator ends the invocation chain: defined variables go out of scope
        after = ctx.derive(
            variables={k: v for k, v in ctx.variables.items() if k not in ctx.defined},
            defined=frozenset(),
        )
        return self._derive(items, after, tree, bindings)

    def _unary(self, op: str) -> "FHIRPath":
        tree = ast.Unary(op, self._base())
        if not self._bound:
            return self._derive(None, None, tree, self._bindings)
        ctx = self._context()
        own = _hidden_name()
        scope = ctx.derive(variables={**ctx.variables, own: list(self._collection())})
        try:
            items = _ENGINE.evaluate(ast.Unary(op, ast.ExternalConstant(own)), scope)
        except EvaluationError as exc:
            self._annotate(exc, tree)
            raise
        return self._derive(items, ctx, tree, self._bindings)

    __hash__ = None  # type: ignore[assignment]  # == builds an expression

    def __eq__(self, other):  # type: ignore[override]
        return self._operator("=", other)

    def __ne__(self, other):  # type: ignore[override]
        return self._operator("!=", other)

    def __lt__(self, other):
        return self._operator("<", other)

    def __le__(self, other):
        return self._operator("<=", other)

    def __gt__(self, other):
        return self._operator(">", other)

    def __ge__(self, other):
        return self._operator(">=", other)

    def __add__(self, other):
        return self._operator("+", other)

    def __radd__(self, other):
        return self._operator("+", other, reflected=True)

    def __sub__(self, other):
        return self._operator("-", other)

    def __rsub__(self, other):
        return self._operator("-", other, reflected=True)

    def __mul__(self, other):
        return self._operator("*", other)

    def __rmul__(self, other):
        return self._operator("*", other, reflected=True)

    def __truediv__(self, other):
        return self._operator("/", other)

    def __rtruediv__(self, other):
        return self._operator("/", other, reflected=True)

    def __floordiv__(self, other):
        return self._operator("div", other)

    def __rfloordiv__(self, other):
        return self._operator("div", other, reflected=True)

    def __mod__(self, other):
        return self._operator("mod", other)

    def __rmod__(self, other):
        return self._operator("mod", other, reflected=True)

    def __or__(self, other):
        return self._operator("|", other)

    def __ror__(self, other):
        return self._operator("|", other, reflected=True)

    def __neg__(self):
        return self._unary("-")

    def __pos__(self):
        return self._unary("+")

    def __invert__(self):
        return self._navigate("not")()

    def and_(self, other: Any) -> "FHIRPath":
        """FHIRPath ``and`` (three-valued logic)."""
        return self._operator("and", other)

    def or_(self, other: Any) -> "FHIRPath":
        """FHIRPath ``or`` (three-valued logic)."""
        return self._operator("or", other)

    def xor(self, other: Any) -> "FHIRPath":
        """FHIRPath ``xor``."""
        return self._operator("xor", other)

    def implies(self, other: Any) -> "FHIRPath":
        """FHIRPath ``implies``."""
        return self._operator("implies", other)

    def equivalent(self, other: Any) -> "FHIRPath":
        """FHIRPath equivalence ``~``."""
        return self._operator("~", other)

    def not_equivalent(self, other: Any) -> "FHIRPath":
        """FHIRPath ``!~``."""
        return self._operator("!~", other)

    def in_(self, other: Any) -> "FHIRPath":
        """FHIRPath membership: ``self in other``."""
        return self._operator("in", other)

    # ---------------------------------------------------- expressions, reuse
    def to_fhirpath(self) -> str:
        """The chain as FHIRPath text, relative to its root (``$this`` for a root).

        Steps made with :meth:`evaluate` on a collection other than the root, and
        negative indexes, have no FHIRPath syntax and are shown as
        ``….evaluate('…')``.
        """
        return unparse(self._base())

    def compile(self) -> CompiledExpression:
        """The chain as a compiled expression, to evaluate against other resources."""
        return CompiledExpression.from_tree(self._base(), self._bindings)

    def bind(
        self,
        resource: Any = None,
        variables: Optional[Dict[str, Any]] = None,
        **options,
    ) -> "FHIRPath":
        """Run the chain against ``resource`` and return the result as a ``FHIRPath``.

        Takes the arguments of :class:`FHIRPath`. Works on unbound chains
        (:data:`P_`) and on bound ones (the same steps, another resource).
        """
        return FHIRPath(resource, variables, **options)._replay(
            self._tree, self._bindings
        )

    def _replay(self, tree: Optional[ast.Node], bindings: Bindings) -> "FHIRPath":
        if tree is None:
            return self
        ctx = self._context()
        scope = ctx.derive(variables={**ctx.variables, **bindings})
        try:
            items, after = _ENGINE.chain(tree, scope)
        except EvaluationError as exc:
            self._annotate(exc, tree)
            raise
        after = after.derive(
            variables={k: v for k, v in after.variables.items() if k not in bindings}
        )
        return self._derive(items, after, tree, bindings)

    # --------------------------------------------------------------- output
    def to_list(self) -> List[Any]:
        """The collection as plain Python values (see :func:`fhirpath.core.evaluate`)."""
        return [
            value for value in map(to_output, self._collection()) if value is not None
        ]

    def to_nodes(self) -> List[Any]:
        """The raw collection items (:class:`fhirpath.core.model.Node` for FHIR data).

        Unlike :meth:`to_list`, this includes primitives that have only extensions.
        """
        return list(self._collection())

    def each(self) -> Iterator["FHIRPath"]:
        """Each item as its own ``FHIRPath``, to keep walking from it.

        Iterating a ``FHIRPath`` gives plain values; this gives chains that keep the
        evaluation context (a Bundle for ``resolve()``, variables, options).
        """
        ctx = self._context()
        for index, item in enumerate(self._collection()):
            if to_output(item) is None:
                continue
            tree = ast.Indexer(self._base(), ast.Literal(index))
            yield self._derive([item], ctx, tree, self._bindings)

    def scalar(self, default: Any = None) -> Any:
        """The single value, or ``default`` when empty; an error for several values."""
        values = self.to_list()
        if not values:
            return default
        if len(values) > 1:
            raise EvaluationError(
                "scalar() needs at most one value, got %d" % len(values),
                self.to_fhirpath(),
            )
        return values[0]

    def first_value(self, default: Any = None) -> Any:
        """The first value, or ``default`` when empty."""
        values = self.to_list()
        return values[0] if values else default

    def __iter__(self) -> Iterator[Any]:
        return iter(self.to_list())

    def __len__(self) -> int:
        """The number of values (the length of :meth:`to_list`)."""
        return len(self.to_list())

    def __contains__(self, value: Any) -> bool:
        return value in self.to_list()

    def __bool__(self) -> bool:
        """Predicate semantics: a single Boolean is itself, otherwise non-empty."""
        values = self.to_list()
        if len(values) == 1 and isinstance(values[0], bool):
            return values[0]
        return len(values) > 0

    def __repr__(self) -> str:
        if not self._bound:
            return "<unbound FHIRPath: %s>" % self.to_fhirpath()
        try:
            return "FHIRPath(%r)" % (self.to_list(),)
        except Exception as exc:  # noqa: B902 - repr must not raise
            return "FHIRPath(<error: %s>)" % exc

    def __dir__(self):
        names = set(object.__dir__(self)) | set(FUNCTIONS) | set(_KEYWORD_FUNCTIONS)
        if self._bound:
            try:
                names |= _element_names(self._collection())
            except EvaluationError as exc:
                # Best-effort introspection: keep default names when evaluation
                # is not possible for the current bound resource/context.
                _ = exc
        return sorted(names)

    # ------------------------------------------------------- copy and pickle
    def __copy__(self):
        return self  # immutable

    def __deepcopy__(self, memo):
        return self  # immutable

    def __reduce__(self):
        return (_restore, (self._origin, self._tree, self._bindings))


#: An unbound chain: builds expressions and reusable rules without a resource.
P_ = FHIRPath._unbound()


def _restore(origin: Optional[_Origin], tree, bindings) -> FHIRPath:
    if origin is None:
        root = FHIRPath._unbound()
        if tree is None:
            return root
        return root._derive(None, None, tree, bindings)
    root = FHIRPath(origin.resource, origin.variables, **origin.options)
    return root._replay(tree, bindings)


def _hidden_name() -> str:
    # a leading space: no FHIRPath variable written by a user can clash
    return " arg_" + secrets.token_hex(4)


def _count_minus(amount: int) -> ast.Node:
    return ast.Binary("-", ast.Function("count"), ast.Literal(amount))


def _position(bound: int) -> ast.Node:
    """A slice bound as a FHIRPath count (``count() - n`` for negative bounds)."""
    return ast.Literal(bound) if bound >= 0 else _count_minus(-bound)


def _literal(value: Any) -> Optional[ast.Literal]:
    if value is None:
        return ast.Literal(None)
    if isinstance(
        value, (bool, str, Long, Decimal, FPDate, FPDateTime, FPTime, Quantity)
    ):
        return ast.Literal(value)
    if isinstance(value, int):
        return ast.Literal(value)
    if isinstance(value, float):
        return ast.Literal(Decimal(repr(value)))
    if isinstance(value, datetime.datetime):
        return ast.Literal(FPDateTime.from_python(value))
    if isinstance(value, datetime.date):
        return ast.Literal(FPDate.from_python(value))
    if isinstance(value, datetime.time):
        return ast.Literal(FPTime.from_python(value))
    return None


def _sort_argument(arg: Any, bindings: Bindings) -> ast.Node:
    if isinstance(arg, (Expr, str)):
        text = arg.text if isinstance(arg, Expr) else arg
        function = parse("sort(%s)" % text)
        assert isinstance(function, ast.Function)
        if len(function.args) != 1:
            raise TypeError("pass one sort key per argument, e.g. sort('family desc')")
        return function.args[0]
    if isinstance(arg, FHIRPath) and not arg._bound:
        bindings.update(arg._bindings)
        return ast.SortArgument(arg._base())
    raise TypeError(
        "sort() keys must be expression strings or P_ chains, e.g. 'family desc'"
    )


def _element_names(items: List[Any]) -> set:
    for item in items:
        if isinstance(item, Node) and item.klass is not None and not item.is_primitive:
            fields, choices = class_fields(item.klass)
            return {n for n, meta in fields.items() if not meta.choice_of} | set(
                choices
            )
    return set()


def _check_element(
    items: List[Any], name: str, term: bool, tree: Optional[ast.Node]
) -> None:
    """``strict=True``: an unknown element name on typed data is an error."""
    for item in items:
        if not isinstance(item, Node):
            continue
        if item.is_primitive:
            if name in ("id", "extension"):
                continue
        elif item.klass is None:
            continue  # untyped data
        else:
            if term and name in item.type_names():
                continue
            fields, choices = class_fields(item.klass)
            if name in fields or name in choices:
                continue
        raise EvaluationError(
            "%s has no element %r" % (item.type_name, name),
            unparse(tree) if tree is not None else name,
        )
