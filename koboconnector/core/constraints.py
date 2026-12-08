"""Évaluateur restreint des contraintes XLSForm (sous-ensemble de XPath).

Pris en charge : ``.``, ``${question}``, nombres, chaînes, ``= != < <= > >=``, ``+ - * div mod``,
``and``, ``or``, ``not()``, ``regex()``, ``string-length()``, ``selected()``,
``count-selected()``, ``today()``, ``number()``, ``string()``, ``date()``, ``true()``,
``false()``. Toute autre construction lève ``Unsupported`` : la contrainte est alors
signalée « non vérifiée » au lieu d'être déclarée valide ou invalide à tort.
"""

import datetime as dt
import re
from typing import Callable, Dict, List, Optional


class Unsupported(Exception):
    pass


_TOKEN = re.compile(r"""\s*(?:
    (?P<num>\d+(?:\.\d+)?|\.\d+) |
    (?P<str>'[^']*'|"[^"]*") |
    (?P<ref>\$\{[^}]+\}) |
    (?P<op><=|>=|!=|=|<|>|\+|-|\*|\(|\)|,) |
    (?P<name>[A-Za-z_][A-Za-z0-9_\-]*) |
    (?P<dot>\.)
)""", re.X)


def _tokens(expr: str) -> List[tuple]:
    out, pos = [], 0
    expr = expr.strip()
    while pos < len(expr):
        m = _TOKEN.match(expr, pos)
        if not m or m.end() == pos:
            raise Unsupported(expr[pos:pos + 15])
        pos = m.end()
        kind = m.lastgroup
        out.append((kind, m.group(kind)))
    return out


def _num(v):
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, dt.date):
        return float((v - dt.date(1970, 1, 1)).days)
    try:
        return float(str(v))
    except (TypeError, ValueError):
        # une date texte se compare en jours
        try:
            return float((dt.date.fromisoformat(str(v)[:10]) - dt.date(1970, 1, 1)).days)
        except ValueError:
            return float("nan")


def _bool(v) -> bool:
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    return bool(v)


def _cmp(a, b, op):
    if isinstance(a, str) and isinstance(b, str) and op in ("=", "!="):
        return (a == b) if op == "=" else (a != b)
    if isinstance(a, str) and isinstance(b, str):
        try:
            a2, b2 = float(a), float(b)
        except ValueError:
            a2, b2 = a, b
    else:
        a2, b2 = _num(a), _num(b)
    return {"=": a2 == b2, "!=": a2 != b2, "<": a2 < b2, "<=": a2 <= b2,
            ">": a2 > b2, ">=": a2 >= b2}[op]


class _Parser:
    def __init__(self, tokens, current, lookup: Callable[[str], Optional[str]]):
        self.t, self.i = tokens, 0
        self.current, self.lookup = current, lookup

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def take(self, value=None):
        tok = self.peek()
        if value is not None and tok[1] != value:
            raise Unsupported(f"attendu {value}")
        self.i += 1
        return tok

    def parse(self):
        v = self.or_()
        if self.i != len(self.t):
            raise Unsupported("fin inattendue")
        return v

    def or_(self):
        v = self.and_()
        while self.peek() == ("name", "or"):
            self.take()
            r = self.and_()
            v = _bool(v) or _bool(r)
        return v

    def and_(self):
        v = self.cmp()
        while self.peek() == ("name", "and"):
            self.take()
            r = self.cmp()
            v = _bool(v) and _bool(r)
        return v

    def cmp(self):
        v = self.add()
        while self.peek()[0] == "op" and self.peek()[1] in ("=", "!=", "<", "<=", ">", ">="):
            op = self.take()[1]
            v = _cmp(v, self.add(), op)
        return v

    def add(self):
        v = self.mul()
        while self.peek()[0] == "op" and self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            r = self.mul()
            v = _num(v) + _num(r) if op == "+" else _num(v) - _num(r)
        return v

    def mul(self):
        v = self.unary()
        while self.peek() in (("op", "*"), ("name", "div"), ("name", "mod")):
            op = self.take()[1]
            r = _num(self.unary())
            if op == "*":
                v = _num(v) * r
            elif op == "div":
                v = _num(v) / r if r else float("nan")
            else:
                v = _num(v) % r if r else float("nan")
        return v

    def unary(self):
        if self.peek() == ("op", "-"):
            self.take()
            return -_num(self.unary())
        return self.primary()

    def primary(self):
        kind, val = self.take()
        if kind == "num":
            return float(val)
        if kind == "str":
            return val[1:-1]
        if kind == "dot":
            return self.current
        if kind == "ref":
            name = val[2:-1]
            ref = self.lookup(name)
            if ref is None:
                raise Unsupported(f"référence {name} inconnue")
            return ref
        if kind == "op" and val == "(":
            v = self.or_()
            self.take(")")
            return v
        if kind == "name":
            if self.peek() != ("op", "("):
                raise Unsupported(val)
            self.take("(")
            args = []
            if self.peek() != ("op", ")"):
                args.append(self.or_())
                while self.peek() == ("op", ","):
                    self.take()
                    args.append(self.or_())
            self.take(")")
            return self.call(val, args)
        raise Unsupported(str(val))

    def call(self, name, args):
        def s(v):
            return "" if v is None else (str(int(v)) if isinstance(v, float) and v.is_integer() else str(v))
        if name == "regex" and len(args) == 2:
            return re.fullmatch(str(args[1]), s(args[0])) is not None
        if name == "string-length" and len(args) == 1:
            return float(len(s(args[0])))
        if name == "selected" and len(args) == 2:
            return s(args[1]) in s(args[0]).split()
        if name == "count-selected" and len(args) == 1:
            return float(len(s(args[0]).split()))
        if name == "not" and len(args) == 1:
            return not _bool(args[0])
        if name == "today" and not args:
            return dt.date.today()
        if name == "now" and not args:
            return dt.date.today()
        if name in ("number", "int") and len(args) == 1:
            n = _num(args[0])
            return float(int(n)) if name == "int" and n == n else n
        if name == "string" and len(args) == 1:
            return s(args[0])
        if name == "date" and len(args) == 1:
            if isinstance(args[0], str):
                return dt.date.fromisoformat(args[0][:10])
            return args[0]
        if name == "true" and not args:
            return True
        if name == "false" and not args:
            return False
        if name == "contains" and len(args) == 2:
            return s(args[1]) in s(args[0])
        if name == "starts-with" and len(args) == 2:
            return s(args[0]).startswith(s(args[1]))
        raise Unsupported(name)


def evaluate(expr: str, current, values: Optional[Dict[str, str]] = None) -> bool:
    """Évalue une contrainte. ``current`` est la valeur de la question (texte XForm),
    ``values`` les autres valeurs de la même soumission, par nom de question."""
    values = values or {}

    # Les valeurs restent du texte, comme en XForm : la conversion en nombre se fait
    # seulement dans les comparaisons et les calculs. Sinon « 00000001 » deviendrait 1
    # avant d'arriver à regex() ou string-length().
    def lookup(name):
        return values.get(name)

    return _bool(_Parser(_tokens(expr), current, lookup).parse())
