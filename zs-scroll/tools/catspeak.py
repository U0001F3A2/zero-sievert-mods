"""Strict, stdlib-only interpreter for Catspeak as used by ZERO Sievert's mod API.

Offline test harness: it runs real mod ``.script`` code against a Python mock of
the game API.  The mock is supplied by the caller as a ``builtins`` dict.

Host API
--------
``env = ModEnv(builtins)``
    One environment per mod (per simulated machine).  ``env.globals`` is the
    MOD-GLOBAL namespace (a plain dict): every name a script assigns without
    ``let`` lands there, and every function defined while running under that
    namespace keeps reading/writing it, wherever it is later called from.

``env.run_file(path_or_source, name=None, namespace=None)``
    Parse and execute top-level code.  ``path_or_source`` is a path (a
    ``PathLike``, an existing file, or any single-line string ending in
    ``.script``) or Catspeak source text.  ``namespace`` defaults to
    ``env.globals``; pass a different dict to model per-file mod variables.
    Returns the script's value (top-level ``return`` or last expression).

``env.load(path_or_source, name=None, namespace=None) -> CatFunction``
    Compile a script into a zero-argument CatFunction without running it
    (useful for a ``ScriptGet("file.script")`` mock).

``env.call(fn, *args)``
    Call a CatFunction (or a builtin, or the name of a mod global holding one)
    from Python, e.g. to dispatch events, filters, timers and callbacks.
    ``CatFunction`` objects are also directly callable: ``fn(*args)``.

``parse(source, name)`` / ``tokenize(source, name)``
    Parse without running (conformance checks).

Builtins
--------
``builtins`` maps names to values.  A non-callable value is a constant
(``fa_center``, ``mb_left`` ...).  A callable value is a game function and is
ALWAYS invoked as ``fn(env, *args)``: ``env`` is the calling ModEnv, ``args``
are the Catspeak values exactly as passed (no padding or truncation; the
Python signature decides what it accepts).  An ``int`` returned by a builtin is
converted to ``float``.

Values
------
undefined -> None; numbers -> float (bool True/False kept distinct, but they
compare equal to 1/0 and are accepted as numbers, like GML); strings -> str;
arrays -> list; structs -> CatStruct (a dict subclass; plain dicts coming from
builtins are accepted as structs too); functions -> CatFunction.  Arrays and
structs have reference semantics.

Strict semantics (in-game these are silent or fatal; here they raise)
---------------------------------------------------------------------
* Reading a name that is not a local, mod global or builtin raises
  ``CatspeakError("unknown variable ...")``.
* Functions see ONLY their own params/lets, mod globals and builtins: there
  are no closures.  Top-level ``let``s are locals of the script's own frame.
* Assigning a name that is not a local creates/sets a MOD GLOBAL.
* Conditions (if/while/and/or/xor/!) accept only bools and numbers
  (number > 0.5 is true).  ``and``/``or``/``xor`` yield bools.
* ``+`` adds number+number or concatenates string+string; anything else raises.
  ``- * / // %`` need numbers; division/``//``/``%`` by zero raise.
  ``//`` truncates toward zero; ``%`` takes the dividend's sign (GML ``mod``).
* ``==``/``!=`` never raise: numbers (and bools) by value, strings by value,
  arrays/structs/functions by identity, mismatched types are unequal.
  ``< <= > >=`` need two numbers or two strings.
* ``a.b`` / ``a["b"]`` on a struct without that key raises (switchable with
  ``ModEnv(strict_missing_keys=False)``, which returns undefined instead).
  Array reads need an integer index in range.  Writing ``arr[len(arr)]``
  appends (GML grows arrays); writing past that raises.
* Errors carry ``.file`` and ``.line`` (and ``.trace``: the Catspeak call chain).
* ``step_budget`` (default 1,000,000) aborts runaway loops with
  ``StepBudgetExceeded``; it counts statements, loop iterations and calls and
  is reset at each OUTERMOST entry (``run_file``/``call`` not nested in another).
  ``max_call_depth`` (default 64) turns runaway recursion into CatspeakError.

Decisions the docs do not settle (see also the tests)
-----------------------------------------------------
* ``let`` is BLOCK-scoped; redeclaring in the same block replaces the binding.
* ``if``/``while``/``do``/``match``/``with``/``func``/``return``/``break``/
  ``continue`` are parsed at expression level, not as operands: they can be a
  statement, an assignment/let right-hand side, an argument, an array/struct
  element, a condition or a return value, but ``1 + if ...`` needs parentheses.
* A block's value is the value of its last statement; ``let``, assignments and
  ``while`` evaluate to undefined.  A function without ``return`` returns its
  body's value (so a body ending in an assignment returns undefined).
* Bare ``return`` has no value only when followed by ``}``, ``;`` or end of
  file; otherwise the next expression (even on the next line) is returned.
* Newlines are not significant: ``f\\n(x)`` is a call and ``a\\n[0]`` an index.
* ``break``/``continue`` outside a loop (of the same function) are syntax errors.
* ``case`` is not in the documented keyword list, so it is a CONTEXTUAL keyword:
  special only directly inside a ``match`` body, a normal identifier elsewhere.
  ``match`` compares with ``==`` semantics and evaluates case values lazily,
  top to bottom.
* Only a top-level ``int`` returned by a builtin is converted to float; ints
  nested inside lists/dicts a builtin returns are left as-is (all operators
  accept them as numbers).
* Unknown string escapes (``"\\q"``) are kept literally; backslash-newline
  removes the newline.  Colour literals must be exactly ``#RRGGBB``.  A number
  immediately followed by a letter/underscore (``1e5``, ``12px``) is a syntax
  error.
* Assigning a builtin's name (without ``let``) creates a mod global that
  shadows the builtin for that namespace (lookup is local -> mod global ->
  builtin); the builtins dict itself is never modified.
* ``true + 1`` is allowed (bools are numbers in GML).
* ``==`` on numbers is exact (no GML epsilon).  Bitwise operators truncate
  their operands to signed 64-bit integers.
* Struct keys used with ``a[k]`` must be strings.
"""

from __future__ import annotations

import math
import os

__all__ = [
    "CatspeakError",
    "CatspeakSyntaxError",
    "StepBudgetExceeded",
    "CatStruct",
    "CatFunction",
    "ModEnv",
    "Program",
    "parse",
    "tokenize",
    "type_name",
]


# ============================================================================
# Errors
# ============================================================================


class CatspeakError(Exception):
    """A Catspeak compile or runtime error, located by ``file`` and ``line``."""

    def __init__(self, message, file=None, line=None):
        super().__init__(message)
        self.message = message
        self.file = file
        self.line = line
        self.trace = []  # innermost first: "<fn> called from file:line"

    def __str__(self):
        text = self.message
        if self.file is not None or self.line is not None:
            text = "%s:%s: %s" % (
                self.file if self.file is not None else "<unknown>",
                self.line if self.line is not None else "?",
                text,
            )
        if self.trace:
            text += "".join("\n  in " + entry for entry in self.trace)
        return text


class CatspeakSyntaxError(CatspeakError):
    """The source could not be tokenized or parsed."""


class StepBudgetExceeded(CatspeakError):
    """The step budget ran out (most likely a runaway loop)."""


class _Fail(Exception):
    """Internal: an operation failed; the evaluator adds file/line."""

    def __init__(self, msg):
        super().__init__(msg)
        self.msg = msg


class _Break(Exception):
    pass


class _Continue(Exception):
    pass


class _Return(Exception):
    def __init__(self, value):
        super().__init__()
        self.value = value


# ============================================================================
# Values
# ============================================================================


class CatStruct(dict):
    """A Catspeak struct: insertion-ordered, compared by identity in Catspeak."""

    __slots__ = ()

    def __repr__(self):
        return "CatStruct(%s)" % dict.__repr__(self)


class CatFunction:
    """A function defined in Catspeak code (``func(...) { ... }`` or a script).

    It is bound to the ModEnv that created it and to the mod-global namespace
    it was defined under; it captures nothing else (no closures).
    """

    __slots__ = ("params", "body", "env", "namespace", "name", "file", "line")

    def __init__(self, params, body, env, namespace, name, file, line):
        self.params = params
        self.body = body
        self.env = env
        self.namespace = namespace
        self.name = name
        self.file = file
        self.line = line

    def __call__(self, *args):
        return self.env.call(self, *args)

    def __repr__(self):
        return "<CatFunction %s(%s) at %s:%s>" % (
            self.name or "<anonymous>",
            ", ".join(self.params),
            self.file,
            self.line,
        )


def type_name(value):
    """The Catspeak-facing type name of a Python value."""
    if value is None:
        return "undefined"
    if value is True or value is False:
        return "bool"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "struct"
    if isinstance(value, CatFunction) or callable(value):
        return "function"
    return "<python %s>" % type(value).__name__


def _norm(value):
    """Normalize a value crossing from Python into Catspeak (int -> float)."""
    if type(value) is int:
        return float(value)
    return value


def _is_num(value):
    return isinstance(value, (int, float))


# ============================================================================
# Lexer
# ============================================================================

_KEYWORDS = frozenset(
    (
        "true false undefined infinity NaN and or xor do if else while with "
        "match let func break continue return new self"
    ).split()
)
_ESCAPES = {'"': '"', "\\": "\\", "t": "\t", "n": "\n", "v": "\v", "f": "\f", "r": "\r"}
_TWO_CHAR_OPS = frozenset(("//", "==", "!=", "<=", ">=", "<<", ">>", "+=", "-=", "*=", "/="))
_ONE_CHAR_OPS = frozenset("+-*/%=<>!&|^~()[]{},:;.")
_FORBIDDEN_OPS = {
    "&&": "'&&' does not exist in Catspeak; use 'and'",
    "||": "'||' does not exist in Catspeak; use 'or'",
    "++": "'++' does not exist in Catspeak; use 'x += 1'",
}
_DIGITS = frozenset("0123456789")
_HEX = frozenset("0123456789abcdefABCDEF")
_IDENT_START = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_")
_IDENT_CHARS = _IDENT_START | _DIGITS
_SPACE = frozenset(" \t\r\f\v")


class Token:
    __slots__ = ("kind", "value", "line")

    def __init__(self, kind, value, line):
        self.kind = kind  # "num" "str" "ident" "kw" "op" "eof"
        self.value = value
        self.line = line

    def __repr__(self):
        return "Token(%s, %r, line %d)" % (self.kind, self.value, self.line)


def _describe(tok):
    if tok.kind == "eof":
        return "end of file"
    if tok.kind == "num":
        return "number %g" % tok.value
    if tok.kind == "str":
        return "string %r" % tok.value
    if tok.kind == "ident":
        return "identifier '%s'" % tok.value
    return "'%s'" % tok.value


def tokenize(source, name="<string>"):
    """Split Catspeak source into a list of Tokens (ending with an "eof" token)."""
    toks = []
    append = toks.append
    i = 0
    n = len(source)
    line = 1

    def fail(msg, at_line=None):
        raise CatspeakSyntaxError(msg, name, line if at_line is None else at_line)

    while i < n:
        c = source[i]
        if c == "\n":
            line += 1
            i += 1
            continue
        if c in _SPACE:
            i += 1
            continue
        # -- line comment (checked before '-' / '-=')
        if c == "-" and i + 1 < n and source[i + 1] == "-":
            j = source.find("\n", i)
            i = n if j < 0 else j
            continue
        # "string" with escapes
        if c == '"':
            start_line = line
            buf = []
            j = i + 1
            while True:
                if j >= n:
                    fail("unterminated string literal", start_line)
                ch = source[j]
                if ch == '"':
                    j += 1
                    break
                if ch == "\\":
                    if j + 1 >= n:
                        fail("unterminated string literal", start_line)
                    esc = source[j + 1]
                    if esc in _ESCAPES:
                        buf.append(_ESCAPES[esc])
                        j += 2
                    elif esc == "\n":  # backslash-newline: drop the newline
                        line += 1
                        j += 2
                    elif esc == "\r" and source.startswith("\n", j + 2):
                        line += 1
                        j += 3
                    else:  # unknown escape: kept literally
                        buf.append("\\")
                        j += 1
                    continue
                if ch == "\n":
                    line += 1
                buf.append(ch)
                j += 1
            append(Token("str", "".join(buf), start_line))
            i = j
            continue
        # @"raw string" (no escapes)
        if c == "@":
            if i + 1 < n and source[i + 1] == '"':
                end = source.find('"', i + 2)
                if end < 0:
                    fail("unterminated raw string literal")
                text = source[i + 2 : end]
                append(Token("str", text, line))
                line += text.count("\n")
                i = end + 1
                continue
            fail("unexpected '@' (raw strings are written @\"...\")")
        # #RRGGBB colour literal
        if c == "#":
            j = i + 1
            while j < n and source[j] in _HEX:
                j += 1
            digits = source[i + 1 : j]
            if len(digits) != 6 or (j < n and source[j] in _IDENT_CHARS):
                fail("malformed colour literal '%s' (expected #RRGGBB)" % source[i : max(j, i + 1)])
            r, g, b = int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16)
            append(Token("num", float(r + g * 256 + b * 65536), line))
            i = j
            continue
        # numbers: 123, 1.5, 0xFF
        if c in _DIGITS:
            if c == "0" and i + 1 < n and source[i + 1] in "xX":
                j = i + 2
                while j < n and source[j] in _HEX:
                    j += 1
                if j == i + 2:
                    fail("malformed hex literal")
                value = float(int(source[i + 2 : j], 16))
            else:
                j = i
                while j < n and source[j] in _DIGITS:
                    j += 1
                if j + 1 < n and source[j] == "." and source[j + 1] in _DIGITS:
                    j += 1
                    while j < n and source[j] in _DIGITS:
                        j += 1
                value = float(source[i:j])
            if j < n and source[j] in _IDENT_CHARS:
                k = j
                while k < n and source[k] in _IDENT_CHARS:
                    k += 1
                fail("malformed number literal '%s'" % source[i:k])
            append(Token("num", value, line))
            i = j
            continue
        # identifiers and keywords
        if c in _IDENT_START:
            j = i + 1
            while j < n and source[j] in _IDENT_CHARS:
                j += 1
            word = source[i:j]
            append(Token("kw" if word in _KEYWORDS else "ident", word, line))
            i = j
            continue
        # operators and punctuation
        two = source[i : i + 2]
        if two in _FORBIDDEN_OPS:
            fail(_FORBIDDEN_OPS[two])
        if two in _TWO_CHAR_OPS:
            append(Token("op", two, line))
            i += 2
            continue
        if c in _ONE_CHAR_OPS:
            append(Token("op", c, line))
            i += 1
            continue
        if c == "?":
            fail("unexpected '?' (Catspeak has no ternary; use 'if a { b } else { c }')")
        fail("unexpected character %r" % c)
    append(Token("eof", None, line))
    return toks


# ============================================================================
# AST
# ============================================================================


class Node:
    __slots__ = ("line",)


class Const(Node):
    __slots__ = ("value",)

    def __init__(self, value, line):
        self.value, self.line = value, line


class Name(Node):
    __slots__ = ("name",)

    def __init__(self, name, line):
        self.name, self.line = name, line


class ArrayLit(Node):
    __slots__ = ("items",)

    def __init__(self, items, line):
        self.items, self.line = items, line


class StructLit(Node):
    __slots__ = ("entries",)

    def __init__(self, entries, line):
        self.entries, self.line = entries, line


class FuncExpr(Node):
    __slots__ = ("params", "body")

    def __init__(self, params, body, line):
        self.params, self.body, self.line = params, body, line


class Unary(Node):
    __slots__ = ("op", "operand")

    def __init__(self, op, operand, line):
        self.op, self.operand, self.line = op, operand, line


class Binary(Node):
    __slots__ = ("op", "left", "right")

    def __init__(self, op, left, right, line):
        self.op, self.left, self.right, self.line = op, left, right, line


class Logical(Node):
    __slots__ = ("op", "left", "right")

    def __init__(self, op, left, right, line):
        self.op, self.left, self.right, self.line = op, left, right, line


class Assign(Node):
    __slots__ = ("op", "target", "value")

    def __init__(self, op, target, value, line):
        self.op, self.target, self.value, self.line = op, target, value, line


class Call(Node):
    __slots__ = ("callee", "args")

    def __init__(self, callee, args, line):
        self.callee, self.args, self.line = callee, args, line


class Member(Node):
    __slots__ = ("obj", "name")

    def __init__(self, obj, name, line):
        self.obj, self.name, self.line = obj, name, line


class Index(Node):
    __slots__ = ("obj", "key")

    def __init__(self, obj, key, line):
        self.obj, self.key, self.line = obj, key, line


class If(Node):
    __slots__ = ("cond", "then", "orelse")

    def __init__(self, cond, then, orelse, line):
        self.cond, self.then, self.orelse, self.line = cond, then, orelse, line


class While(Node):
    __slots__ = ("cond", "body")

    def __init__(self, cond, body, line):
        self.cond, self.body, self.line = cond, body, line


class DoBlock(Node):
    __slots__ = ("body",)

    def __init__(self, body, line):
        self.body, self.line = body, line


class Match(Node):
    __slots__ = ("subject", "cases", "default")

    def __init__(self, subject, cases, default, line):
        self.subject, self.cases, self.default, self.line = subject, cases, default, line


class Return(Node):
    __slots__ = ("value",)

    def __init__(self, value, line):
        self.value, self.line = value, line


class BreakNode(Node):
    __slots__ = ()

    def __init__(self, line):
        self.line = line


class ContinueNode(Node):
    __slots__ = ()

    def __init__(self, line):
        self.line = line


class Let(Node):
    __slots__ = ("name", "value")

    def __init__(self, name, value, line):
        self.name, self.value, self.line = name, value, line


class Block(Node):
    __slots__ = ("stmts",)

    def __init__(self, stmts, line):
        self.stmts, self.line = stmts, line


class With(Node):
    __slots__ = ("target", "body")

    def __init__(self, target, body, line):
        self.target, self.body, self.line = target, body, line


class New(Node):
    __slots__ = ("callee", "args")

    def __init__(self, callee, args, line):
        self.callee, self.args, self.line = callee, args, line


class SelfExpr(Node):
    __slots__ = ()

    def __init__(self, line):
        self.line = line


class Program:
    """A parsed script: ``body`` is the top-level Block, ``name`` the file name."""

    __slots__ = ("body", "name")

    def __init__(self, body, name):
        self.body, self.name = body, name

    @property
    def statements(self):
        return self.body.stmts


# ============================================================================
# Parser
# ============================================================================

_ASSIGN_OPS = frozenset(("=", "+=", "-=", "*=", "/="))
_CONSTANT_KEYWORDS = {
    "true": True,
    "false": False,
    "undefined": None,
    "infinity": math.inf,
    "NaN": math.nan,
}
# Binary operator levels, lowest to highest precedence.
_BINARY_LEVELS = (
    ("kw", frozenset(("or",))),
    ("kw", frozenset(("xor",))),
    ("kw", frozenset(("and",))),
    ("op", frozenset(("==", "!=", "<", "<=", ">", ">="))),
    ("op", frozenset(("|",))),
    ("op", frozenset(("^",))),
    ("op", frozenset(("&",))),
    ("op", frozenset(("<<", ">>"))),
    ("op", frozenset(("+", "-"))),
    ("op", frozenset(("*", "/", "//", "%"))),
)
_CONTROL_KEYWORDS = frozenset(
    ("return", "break", "continue", "if", "while", "do", "match", "with", "func")
)


class _Parser:
    def __init__(self, tokens, name):
        self.toks = tokens
        self.pos = 0
        self.name = name
        self.loop_depth = 0

    # -- token helpers ------------------------------------------------------
    def peek(self):
        return self.toks[self.pos]

    def advance(self):
        tok = self.toks[self.pos]
        if tok.kind != "eof":
            self.pos += 1
        return tok

    def is_op(self, value):
        tok = self.toks[self.pos]
        return tok.kind == "op" and tok.value == value

    def is_kw(self, value):
        tok = self.toks[self.pos]
        return tok.kind == "kw" and tok.value == value

    def error(self, msg, tok=None):
        tok = tok if tok is not None else self.peek()
        raise CatspeakSyntaxError(msg, self.name, tok.line)

    def expect_op(self, value, context):
        if not self.is_op(value):
            self.error("expected '%s' %s, got %s" % (value, context, _describe(self.peek())))
        return self.advance()

    def expect_ident(self, context):
        tok = self.peek()
        if tok.kind != "ident":
            self.error("expected an identifier %s, got %s" % (context, _describe(tok)))
        return self.advance()

    # -- statements ---------------------------------------------------------
    def parse_program(self):
        stmts = []
        while self.peek().kind != "eof":
            stmt = self.parse_statement()
            if stmt is not None:
                stmts.append(stmt)
        return Program(Block(stmts, 1), self.name)

    def parse_statement(self):
        tok = self.peek()
        if tok.kind == "op" and tok.value == ";":
            self.advance()
            return None
        if tok.kind == "kw" and tok.value == "let":
            self.advance()
            name = self.expect_ident("after 'let'")
            value = None
            if self.is_op("="):
                self.advance()
                value = self.parse_expression()
            return Let(name.value, value, tok.line)
        return self.parse_expression()

    def parse_block(self, context):
        open_tok = self.expect_op("{", context)
        stmts = []
        while not self.is_op("}"):
            if self.peek().kind == "eof":
                self.error("missing '}' for the block opened at line %d" % open_tok.line)
            stmt = self.parse_statement()
            if stmt is not None:
                stmts.append(stmt)
        self.advance()
        return Block(stmts, open_tok.line)

    # -- expressions --------------------------------------------------------
    def parse_expression(self):
        tok = self.peek()
        if tok.kind == "kw" and tok.value in _CONTROL_KEYWORDS:
            return getattr(self, "parse_" + tok.value)()
        return self.parse_assign()

    def parse_assign(self):
        left = self.parse_binary(0)
        tok = self.peek()
        if tok.kind == "op" and tok.value in _ASSIGN_OPS:
            if not isinstance(left, (Name, Member, Index)):
                self.error("invalid assignment target before '%s'" % tok.value, tok)
            self.advance()
            value = self.parse_expression()
            return Assign(tok.value, left, value, tok.line)
        return left

    def parse_binary(self, level):
        if level == len(_BINARY_LEVELS):
            return self.parse_unary()
        kind, ops = _BINARY_LEVELS[level]
        left = self.parse_binary(level + 1)
        while True:
            tok = self.peek()
            if tok.kind != kind or tok.value not in ops:
                return left
            self.advance()
            right = self.parse_binary(level + 1)
            if kind == "kw":
                left = Logical(tok.value, left, right, tok.line)
            else:
                left = Binary(tok.value, left, right, tok.line)

    def parse_unary(self):
        tok = self.peek()
        if tok.kind == "op" and tok.value in ("-", "!", "~"):
            self.advance()
            return Unary(tok.value, self.parse_unary(), tok.line)
        return self.parse_postfix()

    def parse_postfix(self):
        if self.is_kw("new"):
            new_tok = self.advance()
            target = self.parse_primary()
            while self.is_op(".") or self.is_op("["):
                target = self.parse_accessor(target)
            args = self.parse_args() if self.is_op("(") else []
            expr = New(target, args, new_tok.line)
        else:
            expr = self.parse_primary()
        while True:
            if self.is_op("("):
                line = self.peek().line
                expr = Call(expr, self.parse_args(), line)
            elif self.is_op(".") or self.is_op("["):
                expr = self.parse_accessor(expr)
            else:
                return expr

    def parse_accessor(self, obj):
        tok = self.advance()
        if tok.value == ".":
            name = self.expect_ident("after '.'")
            return Member(obj, name.value, tok.line)
        key = self.parse_expression()
        self.expect_op("]", "to close the index")
        return Index(obj, key, tok.line)

    def parse_args(self):
        self.expect_op("(", "to start the argument list")
        args = []
        while not self.is_op(")"):
            args.append(self.parse_expression())
            if self.is_op(","):
                self.advance()
            elif not self.is_op(")"):
                self.error("expected ',' or ')' in argument list, got %s" % _describe(self.peek()))
        self.advance()
        return args

    def parse_primary(self):
        tok = self.peek()
        kind = tok.kind
        if kind == "num" or kind == "str":
            self.advance()
            return Const(tok.value, tok.line)
        if kind == "ident":
            self.advance()
            return Name(tok.value, tok.line)
        if kind == "kw":
            word = tok.value
            if word in _CONSTANT_KEYWORDS:
                self.advance()
                return Const(_CONSTANT_KEYWORDS[word], tok.line)
            if word == "self":
                self.advance()
                return SelfExpr(tok.line)
            if word in _CONTROL_KEYWORDS:
                self.error("'%s' cannot be used as an operand here; wrap it in parentheses" % word)
            if word == "let":
                self.error("'let' is only allowed at the start of a statement")
            self.error("unexpected %s" % _describe(tok))
        if kind == "op":
            if tok.value == "(":
                self.advance()
                expr = self.parse_expression()
                self.expect_op(")", "to close '(' from line %d" % tok.line)
                return expr
            if tok.value == "[":
                return self.parse_array()
            if tok.value == "{":
                return self.parse_struct()
        self.error("unexpected %s (expected an expression)" % _describe(tok))

    def parse_array(self):
        open_tok = self.advance()
        items = []
        while not self.is_op("]"):
            if self.peek().kind == "eof":
                self.error("missing ']' for the array opened at line %d" % open_tok.line)
            items.append(self.parse_expression())
            if self.is_op(","):
                self.advance()
            elif not self.is_op("]"):
                self.error("expected ',' or ']' in array literal, got %s" % _describe(self.peek()))
        self.advance()
        return ArrayLit(items, open_tok.line)

    def parse_struct(self):
        open_tok = self.advance()
        entries = []
        while not self.is_op("}"):
            key_tok = self.peek()
            if key_tok.kind not in ("ident", "str"):
                self.error("expected a struct key (identifier or string), got %s" % _describe(key_tok))
            self.advance()
            self.expect_op(":", "after struct key '%s'" % key_tok.value)
            entries.append((key_tok.value, self.parse_expression()))
            if self.is_op(","):
                self.advance()
            elif not self.is_op("}"):
                self.error("expected ',' or '}' in struct literal, got %s" % _describe(self.peek()))
        self.advance()
        return StructLit(entries, open_tok.line)

    # -- control flow (expression level) -----------------------------------
    def parse_return(self):
        tok = self.advance()
        nxt = self.peek()
        if nxt.kind == "eof" or (nxt.kind == "op" and nxt.value in ("}", ";")):
            return Return(None, tok.line)
        return Return(self.parse_expression(), tok.line)

    def parse_break(self):
        tok = self.advance()
        if self.loop_depth == 0:
            self.error("'break' used outside of a while loop", tok)
        return BreakNode(tok.line)

    def parse_continue(self):
        tok = self.advance()
        if self.loop_depth == 0:
            self.error("'continue' used outside of a while loop", tok)
        return ContinueNode(tok.line)

    def parse_if(self):
        tok = self.advance()
        cond = self.parse_expression()
        then = self.parse_block("after the 'if' condition")
        orelse = None
        if self.is_kw("else"):
            self.advance()
            if self.is_kw("if"):
                orelse = self.parse_if()
            else:
                orelse = self.parse_block("after 'else'")
        return If(cond, then, orelse, tok.line)

    def parse_while(self):
        tok = self.advance()
        cond = self.parse_expression()
        self.loop_depth += 1
        try:
            body = self.parse_block("after the 'while' condition")
        finally:
            self.loop_depth -= 1
        return While(cond, body, tok.line)

    def parse_do(self):
        tok = self.advance()
        return DoBlock(self.parse_block("after 'do'"), tok.line)

    def parse_match(self):
        tok = self.advance()
        subject = self.parse_expression()
        self.expect_op("{", "after the 'match' value")
        cases = []
        default = None
        while not self.is_op("}"):
            tok_case = self.peek()
            if tok_case.kind == "ident" and tok_case.value == "case":  # contextual keyword
                case_tok = self.advance()
                if default is not None:
                    self.error("'case' after 'else' in match", case_tok)
                value = self.parse_expression()
                cases.append((value, self.parse_block("after the 'case' value")))
            elif self.is_kw("else"):
                else_tok = self.advance()
                if default is not None:
                    self.error("duplicate 'else' in match", else_tok)
                default = self.parse_block("after 'else' in match")
            else:
                self.error("expected 'case' or 'else' in match, got %s" % _describe(self.peek()))
        self.advance()
        return Match(subject, cases, default, tok.line)

    def parse_with(self):
        tok = self.advance()
        target = self.parse_expression()
        return With(target, self.parse_block("after the 'with' value"), tok.line)

    def parse_func(self):
        tok = self.advance()
        self.expect_op("(", "after 'func'")
        params = []
        while not self.is_op(")"):
            param = self.expect_ident("as a function parameter")
            if param.value in params:
                self.error("duplicate parameter '%s'" % param.value, param)
            params.append(param.value)
            if self.is_op(","):
                self.advance()
            elif not self.is_op(")"):
                self.error("expected ',' or ')' in parameter list, got %s" % _describe(self.peek()))
        self.advance()
        saved = self.loop_depth
        self.loop_depth = 0  # break/continue cannot cross a function boundary
        try:
            body = self.parse_block("for the function body")
        finally:
            self.loop_depth = saved
        return FuncExpr(tuple(params), body, tok.line)


def parse(source, name="<string>"):
    """Parse Catspeak source into a Program (raises CatspeakSyntaxError)."""
    return _Parser(tokenize(source, name), name).parse_program()


# ============================================================================
# Operators
# ============================================================================


def _truthy(value):
    if value is True:
        return True
    if value is False:
        return False
    if isinstance(value, (int, float)):
        return value > 0.5
    raise _Fail("condition must be a bool or number, got %s" % type_name(value))


def _equal(a, b):
    if a is None or b is None:
        return a is b
    a_num = isinstance(a, (int, float))
    b_num = isinstance(b, (int, float))
    if a_num and b_num:
        return float(a) == float(b)
    a_str = isinstance(a, str)
    b_str = isinstance(b, str)
    if a_str and b_str:
        return a == b
    if a_num or b_num or a_str or b_str:
        return False
    return a is b


def _numbers(op, a, b):
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return float(a), float(b)
    hint = ""
    if isinstance(a, str) or isinstance(b, str):
        hint = " (strings must be converted explicitly, e.g. with Real())"
    raise _Fail("operator '%s' needs numbers, got %s and %s%s" % (op, type_name(a), type_name(b), hint))


def _op_add(a, b):
    if isinstance(a, str):
        if isinstance(b, str):
            return a + b
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return float(a) + float(b)
    hint = ""
    if isinstance(a, str) or isinstance(b, str):
        hint = " (convert with String() first)"
    raise _Fail("cannot apply '+' to %s and %s%s" % (type_name(a), type_name(b), hint))


def _op_sub(a, b):
    a, b = _numbers("-", a, b)
    return a - b


def _op_mul(a, b):
    a, b = _numbers("*", a, b)
    return a * b


def _op_div(a, b):
    a, b = _numbers("/", a, b)
    if b == 0:
        raise _Fail("division by zero")
    return a / b


def _op_intdiv(a, b):
    a, b = _numbers("//", a, b)
    if b == 0:
        raise _Fail("integer division by zero")
    q = a / b
    if math.isinf(q) or math.isnan(q):
        return q
    return float(math.trunc(q))


def _op_mod(a, b):
    a, b = _numbers("%", a, b)
    if b == 0:
        raise _Fail("modulo by zero")
    try:
        return math.fmod(a, b)
    except ValueError:  # fmod(inf, x)
        return math.nan


def _to_int64(op, value):
    if not isinstance(value, (int, float)):
        raise _Fail("operator '%s' needs numbers, got %s" % (op, type_name(value)))
    f = float(value)
    if math.isinf(f) or math.isnan(f):
        raise _Fail("operator '%s' cannot convert %r to an integer" % (op, f))
    return ((int(f) + (1 << 63)) % (1 << 64)) - (1 << 63)


def _wrap64(i):
    return float(((i + (1 << 63)) % (1 << 64)) - (1 << 63))


def _op_band(a, b):
    return _wrap64(_to_int64("&", a) & _to_int64("&", b))


def _op_bor(a, b):
    return _wrap64(_to_int64("|", a) | _to_int64("|", b))


def _op_bxor(a, b):
    return _wrap64(_to_int64("^", a) ^ _to_int64("^", b))


def _op_shl(a, b):
    x, s = _to_int64("<<", a), _to_int64("<<", b)
    if s < 0:
        raise _Fail("negative shift count")
    return 0.0 if s >= 64 else _wrap64(x << s)


def _op_shr(a, b):
    x, s = _to_int64(">>", a), _to_int64(">>", b)
    if s < 0:
        raise _Fail("negative shift count")
    return _wrap64(x >> min(s, 63))


def _comparison(op, test):
    def compare(a, b):
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return test(float(a), float(b))
        if isinstance(a, str) and isinstance(b, str):
            return test(a, b)
        raise _Fail("operator '%s' needs two numbers or two strings, got %s and %s" % (op, type_name(a), type_name(b)))

    return compare


_BINARY_OPS = {
    "+": _op_add,
    "-": _op_sub,
    "*": _op_mul,
    "/": _op_div,
    "//": _op_intdiv,
    "%": _op_mod,
    "==": _equal,
    "!=": lambda a, b: not _equal(a, b),
    "<": _comparison("<", lambda a, b: a < b),
    "<=": _comparison("<=", lambda a, b: a <= b),
    ">": _comparison(">", lambda a, b: a > b),
    ">=": _comparison(">=", lambda a, b: a >= b),
    "&": _op_band,
    "|": _op_bor,
    "^": _op_bxor,
    "<<": _op_shl,
    ">>": _op_shr,
}
_COMPOUND = {"+=": _op_add, "-=": _op_sub, "*=": _op_mul, "/=": _op_div}


def _array_index(key):
    if isinstance(key, (int, float)):
        if isinstance(key, float) and not key.is_integer():
            raise _Fail("array index must be an integer, got %r" % key)
        return int(key)
    raise _Fail("array index must be a number, got %s" % type_name(key))


def _struct_key(key):
    if isinstance(key, str):
        return key
    raise _Fail("struct key must be a string, got %s" % type_name(key))


def _callee_desc(node):
    if isinstance(node, Name):
        return "'%s'" % node.name
    if isinstance(node, Member):
        return "'.%s'" % node.name
    return "expression"


# ============================================================================
# Evaluator
# ============================================================================


class _Frame:
    __slots__ = ("scopes", "namespace", "file")

    def __init__(self, scopes, namespace, file):
        self.scopes = scopes
        self.namespace = namespace
        self.file = file


def _read_source(path_or_source, name):
    if isinstance(path_or_source, os.PathLike):
        path = os.fspath(path_or_source)
    elif isinstance(path_or_source, str) and "\n" not in path_or_source and (
        path_or_source.endswith(".script") or os.path.isfile(path_or_source)
    ):
        path = path_or_source
    else:
        return path_or_source, (name if name is not None else "<string>")
    with open(path, "r", encoding="utf-8-sig") as handle:
        source = handle.read()
    return source, (name if name is not None else path)


class ModEnv:
    """One mod's runtime: mod-global namespace + builtins + safety limits."""

    def __init__(
        self,
        builtins=None,
        *,
        globals=None,
        step_budget=1_000_000,
        max_call_depth=64,
        strict_missing_keys=True,
    ):
        self.builtins = builtins if builtins is not None else {}
        self.globals = globals if globals is not None else {}
        self.step_budget = step_budget
        self.max_call_depth = max_call_depth
        self.strict_missing_keys = strict_missing_keys
        self.steps = 0  # steps used since the current outermost entry began
        self._active = 0  # nesting of run_file/call entries
        self._depth = 0  # Catspeak call depth

    # -- host API -----------------------------------------------------------
    def load(self, path_or_source, name=None, namespace=None):
        """Compile a script into a zero-argument CatFunction (not run)."""
        source, name = _read_source(path_or_source, name)
        program = parse(source, name)
        ns = self.globals if namespace is None else namespace
        return CatFunction((), program.body, self, ns, name, name, 1)

    def run_file(self, path_or_source, name=None, namespace=None):
        """Parse and run a script's top-level code; return its value."""
        return self.call(self.load(path_or_source, name, namespace))

    def call(self, fn, *args):
        """Call a CatFunction / builtin / mod-global function name from Python."""
        if isinstance(fn, str):
            if fn not in self.globals:
                raise CatspeakError("unknown mod variable '%s'" % fn)
            fn = self.globals[fn]
        if isinstance(fn, CatFunction) and fn.env is not self:
            return fn.env.call(fn, *args)
        args = [_norm(a) for a in args]
        outermost = self._active == 0
        if outermost:
            self.steps = 0
            self._depth = 0
        self._active += 1
        try:
            if isinstance(fn, CatFunction):
                return self._invoke(fn, args, None)
            if callable(fn):
                return _norm(fn(self, *args))
            raise CatspeakError("cannot call a %s; it is not a function" % type_name(fn))
        except RecursionError as exc:
            if not outermost:
                raise
            raise CatspeakError(
                "Python recursion limit reached (runaway recursion?); lower max_call_depth"
            ) from exc
        finally:
            self._active -= 1

    # -- internals ----------------------------------------------------------
    def _err(self, frame, node, msg):
        return CatspeakError(msg, frame.file, node.line)

    def _budget_error(self, file, line):
        return StepBudgetExceeded(
            "step budget of %d exceeded (runaway loop?)" % self.step_budget, file, line
        )

    def _eval(self, node, frame):
        return _DISPATCH[node.__class__](self, node, frame)

    def _invoke(self, fn, args, call_site):
        self._depth += 1
        try:
            if self._depth > self.max_call_depth:
                file, line = call_site if call_site is not None else (fn.file, fn.line)
                raise CatspeakError(
                    "call depth exceeded %d (runaway recursion?)" % self.max_call_depth, file, line
                )
            self.steps += 1
            if self.step_budget is not None and self.steps > self.step_budget:
                raise self._budget_error(fn.file, fn.line)
            scope = {}
            nargs = len(args)
            for i, param in enumerate(fn.params):
                scope[param] = args[i] if i < nargs else None
            frame = _Frame([scope], fn.namespace, fn.file)
            try:
                return self._exec_block(fn.body, frame)
            except _Return as ret:
                return ret.value
        except CatspeakError as exc:
            if call_site is not None:
                exc.trace.append(
                    "%s (defined at %s:%s) called from %s:%s"
                    % (fn.name or "<anonymous func>", fn.file, fn.line, call_site[0], call_site[1])
                )
            raise
        finally:
            self._depth -= 1

    def _exec_block(self, block, frame):
        scopes = frame.scopes
        scopes.append({})
        try:
            value = None
            budget = self.step_budget
            for stmt in block.stmts:
                self.steps += 1
                if budget is not None and self.steps > budget:
                    raise self._budget_error(frame.file, stmt.line)
                value = _DISPATCH[stmt.__class__](self, stmt, frame)
            return value
        finally:
            scopes.pop()

    def _truth(self, value, frame, node, what):
        try:
            return _truthy(value)
        except _Fail as exc:
            raise self._err(frame, node, "%s: %s" % (what, exc.msg)) from None

    # -- node evaluators ----------------------------------------------------
    def _ev_Const(self, node, frame):
        return node.value

    def _ev_Name(self, node, frame):
        name = node.name
        scopes = frame.scopes
        for k in range(len(scopes) - 1, -1, -1):
            scope = scopes[k]
            if name in scope:
                return scope[name]
        namespace = frame.namespace
        if name in namespace:
            return namespace[name]
        builtins = self.builtins
        if name in builtins:
            return builtins[name]
        raise self._err(
            frame,
            node,
            "unknown variable '%s' (not a local, mod variable or builtin; functions cannot "
            "see the let variables of enclosing code; in-game this reads as undefined)" % name,
        )

    def _ev_ArrayLit(self, node, frame):
        return [_DISPATCH[item.__class__](self, item, frame) for item in node.items]

    def _ev_StructLit(self, node, frame):
        struct = CatStruct()
        for key, expr in node.entries:
            struct[key] = _DISPATCH[expr.__class__](self, expr, frame)
        return struct

    def _ev_FuncExpr(self, node, frame):
        return CatFunction(node.params, node.body, self, frame.namespace, None, frame.file, node.line)

    def _ev_Unary(self, node, frame):
        value = _DISPATCH[node.operand.__class__](self, node.operand, frame)
        op = node.op
        if op == "!":
            return not self._truth(value, frame, node, "operand of '!'")
        try:
            if op == "-":
                if isinstance(value, (int, float)):
                    return -float(value)
                raise _Fail("unary '-' needs a number, got %s" % type_name(value))
            return _wrap64(~_to_int64("~", value))
        except _Fail as exc:
            raise self._err(frame, node, exc.msg) from None

    def _ev_Binary(self, node, frame):
        a = _DISPATCH[node.left.__class__](self, node.left, frame)
        b = _DISPATCH[node.right.__class__](self, node.right, frame)
        try:
            return _BINARY_OPS[node.op](a, b)
        except _Fail as exc:
            raise self._err(frame, node, exc.msg) from None

    def _ev_Logical(self, node, frame):
        op = node.op
        what = "operand of '%s'" % op
        left = self._truth(self._eval(node.left, frame), frame, node, what)
        if op == "and":
            if not left:
                return False
            return self._truth(self._eval(node.right, frame), frame, node, what)
        if op == "or":
            if left:
                return True
            return self._truth(self._eval(node.right, frame), frame, node, what)
        return left != self._truth(self._eval(node.right, frame), frame, node, what)

    def _member_get(self, obj, name, frame, node):
        if isinstance(obj, dict):
            if name in obj:
                return obj[name]
            if not self.strict_missing_keys:
                return None
            raise self._err(frame, node, "struct has no member '%s'" % name)
        raise self._err(frame, node, "cannot read member '.%s' of %s" % (name, type_name(obj)))

    def _member_set(self, obj, name, value, frame, node):
        if isinstance(obj, dict):
            obj[name] = value
            return
        raise self._err(frame, node, "cannot set member '.%s' on %s" % (name, type_name(obj)))

    def _index_get(self, obj, key, frame, node):
        try:
            if isinstance(obj, list):
                i = _array_index(key)
                if 0 <= i < len(obj):
                    return obj[i]
                raise _Fail("array index %d out of range (length %d)" % (i, len(obj)))
            if isinstance(obj, dict):
                k = _struct_key(key)
                if k in obj:
                    return obj[k]
                if not self.strict_missing_keys:
                    return None
                raise _Fail("struct has no key '%s'" % k)
            raise _Fail("cannot index %s" % type_name(obj))
        except _Fail as exc:
            raise self._err(frame, node, exc.msg) from None

    def _index_set(self, obj, key, value, frame, node):
        try:
            if isinstance(obj, list):
                i = _array_index(key)
                n = len(obj)
                if 0 <= i < n:
                    obj[i] = value
                elif i == n:
                    obj.append(value)
                else:
                    raise _Fail(
                        "array index %d out of range for assignment (length %d; only index "
                        "== length may append)" % (i, n)
                    )
                return
            if isinstance(obj, dict):
                obj[_struct_key(key)] = value
                return
            raise _Fail("cannot index-assign into %s" % type_name(obj))
        except _Fail as exc:
            raise self._err(frame, node, exc.msg) from None

    def _set_name(self, frame, node, value):
        name = node.name
        scopes = frame.scopes
        for k in range(len(scopes) - 1, -1, -1):
            scope = scopes[k]
            if name in scope:
                scope[name] = value
                return
        frame.namespace[name] = value  # not a local: set/create a mod global

    def _ev_Assign(self, node, frame):
        target = node.target
        op = node.op
        cls = target.__class__
        if cls is Name:
            if op == "=":
                value = self._eval(node.value, frame)
            else:
                current = self._ev_Name(target, frame)
                value = self._combine(op, current, self._eval(node.value, frame), frame, node)
            self._set_name(frame, target, value)
            label = target.name
        elif cls is Member:
            obj = self._eval(target.obj, frame)
            if op == "=":
                value = self._eval(node.value, frame)
            else:
                current = self._member_get(obj, target.name, frame, target)
                value = self._combine(op, current, self._eval(node.value, frame), frame, node)
            self._member_set(obj, target.name, value, frame, target)
            label = target.name
        else:
            obj = self._eval(target.obj, frame)
            key = self._eval(target.key, frame)
            if op == "=":
                value = self._eval(node.value, frame)
            else:
                current = self._index_get(obj, key, frame, target)
                value = self._combine(op, current, self._eval(node.value, frame), frame, node)
            self._index_set(obj, key, value, frame, target)
            label = key if isinstance(key, str) else None
        if label is not None and isinstance(value, CatFunction) and value.name is None:
            value.name = label
        return None  # assignments evaluate to undefined

    def _combine(self, op, current, rhs, frame, node):
        try:
            return _COMPOUND[op](current, rhs)
        except _Fail as exc:
            raise self._err(frame, node, "'%s': %s" % (op, exc.msg)) from None

    def _ev_Call(self, node, frame):
        callee = self._eval(node.callee, frame)
        args = [_DISPATCH[a.__class__](self, a, frame) for a in node.args]
        if callee.__class__ is CatFunction:
            if callee.env is self:
                return self._invoke(callee, args, (frame.file, node.line))
            return callee.env.call(callee, *args)
        if callee is None or isinstance(callee, (bool, int, float, str, list, dict)) or not callable(callee):
            raise self._err(
                frame,
                node,
                "cannot call %s: it is %s, not a function"
                % (_callee_desc(node.callee), type_name(callee)),
            )
        desc = _callee_desc(node.callee)
        try:
            result = callee(self, *args)
        except CatspeakError as exc:
            if exc.line is None:
                exc.file, exc.line = frame.file, node.line
            else:
                exc.trace.append("builtin %s called from %s:%s" % (desc, frame.file, node.line))
            raise
        except Exception as exc:  # mock bug or assertion: keep its type, add location
            exc.add_note("[catspeak] raised by builtin %s called at %s:%s" % (desc, frame.file, node.line))
            raise
        return _norm(result)

    def _ev_Member(self, node, frame):
        return self._member_get(self._eval(node.obj, frame), node.name, frame, node)

    def _ev_Index(self, node, frame):
        obj = self._eval(node.obj, frame)
        key = self._eval(node.key, frame)
        return self._index_get(obj, key, frame, node)

    def _ev_If(self, node, frame):
        while True:
            cond = self._eval(node.cond, frame)
            if self._truth(cond, frame, node, "'if' condition"):
                return self._exec_block(node.then, frame)
            orelse = node.orelse
            if orelse is None:
                return None
            if orelse.__class__ is Block:
                return self._exec_block(orelse, frame)
            node = orelse  # else if

    def _ev_While(self, node, frame):
        budget = self.step_budget
        cond_node = node.cond
        body = node.body
        while True:
            self.steps += 1
            if budget is not None and self.steps > budget:
                raise self._budget_error(frame.file, node.line)
            cond = self._eval(cond_node, frame)
            if not self._truth(cond, frame, node, "'while' condition"):
                return None
            try:
                self._exec_block(body, frame)
            except _Break:
                return None
            except _Continue:
                pass

    def _ev_DoBlock(self, node, frame):
        return self._exec_block(node.body, frame)

    def _ev_Match(self, node, frame):
        subject = self._eval(node.subject, frame)
        for value_node, body in node.cases:
            if _equal(subject, self._eval(value_node, frame)):
                return self._exec_block(body, frame)
        if node.default is not None:
            return self._exec_block(node.default, frame)
        return None

    def _ev_Return(self, node, frame):
        value = None if node.value is None else self._eval(node.value, frame)
        raise _Return(value)

    def _ev_BreakNode(self, node, frame):
        raise _Break()

    def _ev_ContinueNode(self, node, frame):
        raise _Continue()

    def _ev_Let(self, node, frame):
        value = None if node.value is None else self._eval(node.value, frame)
        if isinstance(value, CatFunction) and value.name is None:
            value.name = node.name
        frame.scopes[-1][node.name] = value
        return None

    def _ev_Block(self, node, frame):
        return self._exec_block(node, frame)

    def _ev_With(self, node, frame):
        raise NotImplementedError("%s:%s: 'with' is not supported by this harness" % (frame.file, node.line))

    def _ev_New(self, node, frame):
        raise NotImplementedError("%s:%s: 'new' is not supported by this harness" % (frame.file, node.line))

    def _ev_SelfExpr(self, node, frame):
        raise NotImplementedError("%s:%s: 'self' is not supported by this harness" % (frame.file, node.line))


_DISPATCH = {
    cls: getattr(ModEnv, "_ev_" + cls.__name__)
    for cls in (
        Const, Name, ArrayLit, StructLit, FuncExpr, Unary, Binary, Logical, Assign, Call,
        Member, Index, If, While, DoBlock, Match, Return, BreakNode, ContinueNode, Let,
        Block, With, New, SelfExpr,
    )
}
