"""Tests for tools/catspeak.py (stdlib unittest only).

Run:
  python -I -m unittest discover -s <repo>/tests -p "test_catspeak.py" -v
"""

import glob
import math
import os
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True  # keep tools/ free of __pycache__
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(_HERE), "tools"))

import catspeak as cs  # noqa: E402

WORKSHOP = "C:/Program Files (x86)/Steam/steamapps/workshop/content/1782120"


def ev(source, **kw):
    """Run source in a fresh env and return the script's value."""
    return cs.ModEnv({}, **kw).run_file(source, "t.script")


def expr(text, **kw):
    return ev("return " + text, **kw)


def make_env(**kw):
    """An env with a few host builtins that record what they receive."""
    events = {}
    shown = []
    seen_envs = []

    def EventAssignFunction(env, name, fn):
        seen_envs.append(env)
        events.setdefault(name, []).append(fn)

    def ArrayPush(env, arr, value):
        arr.append(value)

    def ArrayLength(env, arr):
        return len(arr)

    def show(env, value):
        shown.append(value)

    builtins = {
        "EventAssignFunction": EventAssignFunction,
        "ArrayPush": ArrayPush,
        "ArrayLength": ArrayLength,
        "show": show,
        "fa_center": 1,
    }
    env = cs.ModEnv(builtins, **kw)
    env.events = events
    env.shown = shown
    env.seen_envs = seen_envs
    return env


def fire(env, name, *args):
    return [env.call(fn, *args) for fn in env.events.get(name, [])]


class LexicalTests(unittest.TestCase):
    def test_comments_and_semicolonless_code(self):
        env = cs.ModEnv({})
        env.run_file(
            "-- a whole-line comment\n"
            "a = 1 -- trailing comment\n"
            "b = 2; c = a + b;;\n"
            "d = a--b is a comment, so d = a\n"
            'e = "not -- a comment"\n'
            "f = 1 g = 2\n"
            "i = 5\n"
            "i--\n"
            "j = i\n",
            "t.script",
        )
        g = env.globals
        self.assertEqual((g["a"], g["b"], g["c"], g["d"]), (1, 2, 3, 1))
        self.assertEqual(g["e"], "not -- a comment")
        self.assertEqual((g["f"], g["g"], g["j"]), (1, 2, 5))

    def test_numbers(self):
        self.assertEqual(expr("[10, 1.5, 0xFF, 0x1f, infinity]"), [10.0, 1.5, 255.0, 31.0, math.inf])
        self.assertIsInstance(expr("10"), float)
        self.assertTrue(math.isnan(expr("NaN")))
        with self.assertRaises(cs.CatspeakSyntaxError):
            ev("x = 1e5")

    def test_string_escapes(self):
        self.assertEqual(expr(r'"q\"b\\s\tt\nn\vv\ff\rr"'), 'q"b\\s\tt\nn\vv\ff\rr')
        self.assertEqual(expr('"ab\\\ncd"'), "abcd")  # backslash-newline
        self.assertEqual(expr(r'"a\qb"'), "a\\qb")  # unknown escape kept literally

    def test_multiline_strings_keep_line_numbers(self):
        self.assertEqual(expr('"line1\nline2"'), "line1\nline2")
        with self.assertRaises(cs.CatspeakError) as cm:
            ev('x = "a\nb\nc"\ny = nope')
        self.assertEqual(cm.exception.line, 4)

    def test_raw_strings(self):
        self.assertEqual(expr(r'@"\hello\"'), "\\hello\\")
        self.assertEqual(expr('@"a\\n\nb"'), "a\\n\nb")

    def test_unterminated_string(self):
        with self.assertRaises(cs.CatspeakSyntaxError):
            ev('x = "abc')
        with self.assertRaises(cs.CatspeakSyntaxError):
            ev('x = @"abc')

    def test_colour_literal(self):
        self.assertEqual(expr("#e00707"), 0xE0 + 0x07 * 256 + 0x07 * 65536)
        self.assertEqual(expr("#FFFFFF"), 16777215)
        self.assertEqual(expr("#0000FF"), 255 * 65536)
        for bad in ("#FFF", "#GGGGGG", "#FFFFFFFF"):
            with self.subTest(bad=bad), self.assertRaises(cs.CatspeakSyntaxError):
                ev("x = " + bad)

    def test_keyword_literals(self):
        self.assertEqual(expr("[true, false, undefined]"), [True, False, None])
        with self.assertRaises(cs.CatspeakSyntaxError):
            ev("let if = 1")

    def test_c_style_operators_are_syntax_errors(self):
        cases = {
            "x = a && b": "and",
            "x = a || b": "or",
            "x = 1\nx++\ny = 2": "+=",
            "x = 1\n++x": "+=",
        }
        for src, hint in cases.items():
            with self.subTest(src=src):
                with self.assertRaises(cs.CatspeakSyntaxError) as cm:
                    ev(src)
                self.assertIn(hint, str(cm.exception))
        with self.assertRaises(cs.CatspeakSyntaxError):
            ev("x = true ? 1 : 2")
        # a single & / | is bitwise and still fine
        self.assertEqual(expr("6 & 3"), 2)
        self.assertEqual(expr("6 | 1"), 7)


class PrecedenceTests(unittest.TestCase):
    CASES = [
        ("1 + 2 * 3", 7),
        ("(1 + 2) * 3", 9),
        ("10 - 4 - 3", 3),
        ("2 * 3 % 4", 2),
        ("-2 * 3", -6),
        ("- 2 + 5", 3),
        ("12 // 5 * 5", 10),
        ("1 << 2 + 1", 8),  # additive binds tighter than shift
        ("6 & 3 == 2", True),  # bitwise binds tighter than equality (not C)
        ("1 | 2 ^ 3 & 1", 3),  # & > ^ > |
        ("2 == 2 < 3", True),  # equality/relational share one left-assoc level
        ("true or false and false", True),  # and > or
        ("true xor true and false", True),  # and > xor
        ("true or true xor true", True),  # xor > or
        ("!true == false", True),
        ("!(1 > 2)", True),
        ("2 + 3 > 4 and 1 < 2", True),
        ("~0", -1),
        ("5 >> 1", 2),
        ("0x10 | 1", 17),
    ]

    def test_precedence_table(self):
        for text, expected in self.CASES:
            with self.subTest(expr=text):
                self.assertEqual(expr(text), expected)

    def test_assignment_is_lowest_and_compound(self):
        env = cs.ModEnv({})
        env.run_file("x = 1 + 2 * 3\ny = 1 < 2 and 3 < 4\nz = 10\nz += 5\nz -= 3\nz *= 2\nz /= 4", "t")
        self.assertEqual(env.globals["x"], 7)
        self.assertIs(env.globals["y"], True)
        self.assertEqual(env.globals["z"], 6)

    def test_invalid_assignment_target(self):
        with self.assertRaises(cs.CatspeakSyntaxError):
            ev("1 + 2 = 3")


class ArithmeticTests(unittest.TestCase):
    def test_integer_division_truncates_toward_zero(self):
        for text, expected in [("7 // 2", 3), ("-7 // 2", -3), ("7 // -2", -3), ("-7 // -2", 3), ("7.5 // 2", 3)]:
            with self.subTest(expr=text):
                self.assertEqual(expr(text), expected)

    def test_modulo_follows_dividend_sign(self):
        for text, expected in [("7 % 3", 1), ("-7 % 3", -1), ("7 % -3", 1), ("-7 % -3", -1), ("5.5 % 2", 1.5)]:
            with self.subTest(expr=text):
                self.assertEqual(expr(text), expected)

    def test_division(self):
        self.assertEqual(expr("7 / 2"), 3.5)
        self.assertIsInstance(expr("4 / 2"), float)

    def test_division_by_zero_raises(self):
        for text in ("1 / 0", "1 // 0", "1 % 0", "1 / (2 - 2)"):
            with self.subTest(expr=text):
                with self.assertRaises(cs.CatspeakError) as cm:
                    expr(text)
                self.assertIn("zero", str(cm.exception))

    def test_bools_are_numbers(self):
        self.assertEqual(expr("true + 1"), 2)
        self.assertIs(expr("true == 1"), True)
        self.assertIs(expr("false == 0"), True)
        self.assertIs(expr("true"), True)  # bool stays bool

    def test_equality(self):
        cases = [
            ("1 == 1.0", True),
            ('"a" == "a"', True),
            ('"1" == 1', False),
            ("undefined == undefined", True),
            ("undefined == 0", False),
            ("undefined == false", False),
            ('undefined != "x"', True),
            ("[1] == [1]", False),
            ("{} == {}", False),
        ]
        for text, expected in cases:
            with self.subTest(expr=text):
                self.assertIs(expr(text), expected)
        self.assertIs(ev("let a = [1]\nlet b = a\nreturn a == b"), True)
        self.assertIs(ev("let f = func() {}\nlet g = f\nreturn f == g and f != (func() {})"), True)

    def test_comparisons(self):
        self.assertIs(expr('"a" < "b"'), True)
        self.assertIs(expr("2 >= 2"), True)
        for text in ('1 < "2"', "undefined < 1", "[] < []", "{} >= 1"):
            with self.subTest(expr=text), self.assertRaises(cs.CatspeakError):
                expr(text)


class ControlFlowTests(unittest.TestCase):
    def test_if_expression_value(self):
        self.assertEqual(expr('if 1 > 0 { "yes" } else { "no" }'), "yes")
        self.assertIsNone(expr('if (1 > 2) { "yes" }'))
        self.assertIsNone(expr("if true { }"))
        src = 'let x = 5\nreturn if x < 3 { "small" } else if x < 10 { "medium" } else { "large" }'
        self.assertEqual(ev(src), "medium")
        self.assertEqual(expr("[if true { 1 } else { 2 }, 3]"), [1, 3])

    def test_return_if_expression_from_pitfalls(self):
        env = cs.ModEnv({})
        env.run_file("Check = func(_ok) { return if _ok { 0 } else { 1 } }", "t")
        self.assertEqual(env.call("Check", True), 0)
        self.assertEqual(env.call("Check", False), 1)

    def test_control_flow_is_not_an_operand(self):
        # if/while/match/do/func are expression-level forms: usable as statements,
        # right-hand sides, arguments and return values, but an operator operand
        # needs parentheses (and a following "(" / "[" starts a new statement).
        with self.assertRaises(cs.CatspeakSyntaxError):
            ev("x = 1 + if true { 1 } else { 2 }")
        self.assertEqual(expr("1 + (if true { 1 } else { 2 })"), 2)
        env = make_env()
        env.run_file("if true { a = 1 }\n(show)(2)\nb = [3][0]", "t")
        self.assertEqual(env.shown, [2])
        self.assertEqual(env.globals["b"], 3)

    def test_brace_after_condition_is_a_block(self):
        env = cs.ModEnv({})
        env.run_file(
            "let s = { a : 1, flag : true }\n"
            'if s.a == 1 { r = "block" }\n'
            "v = if s.flag { 1 } else { 0 }\n"
            "w = if true { { k : 1 } } else { 0 }\n",
            "t",
        )
        self.assertEqual(env.globals["r"], "block")
        self.assertEqual(env.globals["v"], 1)
        self.assertEqual(env.globals["w"], {"k": 1})

    def test_while_break_continue(self):
        src = """
        let i = 0
        let total = 0
        while i < 10 {
            i += 1
            if i % 2 == 0 { continue }
            if i > 7 { break }
            total += i
        }
        return total
        """
        self.assertEqual(ev(src), 1 + 3 + 5 + 7)
        nested = """
        let out = 0
        let a = 0
        while a < 3 {
            let b = 0
            while true {
                b += 1
                if b >= 2 { break }
            }
            out += b
            a += 1
        }
        return out
        """
        self.assertEqual(ev(nested), 6)
        self.assertIsNone(expr("while false { }"))

    def test_do_block(self):
        self.assertEqual(expr("do { let a = 2\n a * 21 }"), 42)

    def test_match(self):
        env = cs.ModEnv({})
        env.run_file(
            """
            Pick = func(p) {
                let colour = 0
                match p {
                    case "Dave" { colour = #e00707 }
                    case "Rose" { colour = #b536da }
                    else { colour = -1 }
                }
                return colour
            }
            """,
            "t",
        )
        self.assertEqual(env.call("Pick", "Rose"), 0xB5 + 0x36 * 256 + 0xDA * 65536)
        self.assertEqual(env.call("Pick", "Nobody"), -1)
        self.assertEqual(expr('match 2 { case 1 { "one" } case 2 { "two" } }'), "two")
        self.assertIsNone(expr('match 3 { case 1 { "one" } }'))
        self.assertEqual(expr('match "1" { case 1 { "num" } else { "other" } }'), "other")
        # case values are evaluated lazily, top to bottom
        self.assertEqual(expr('match 1 { case 1 { "a" } case nope { "b" } }'), "a")
        with self.assertRaises(cs.CatspeakSyntaxError):
            ev("match 1 { else { } case 1 { } }")
        # 'case' is only special inside a match body (it is not in the keyword list)
        self.assertEqual(ev("case = 3\nreturn match case { case 3 { case + 1 } }"), 4)

    def test_implicit_return_and_assignment_value(self):
        env = cs.ModEnv({})
        env.run_file("Twice = func(a) { a * 2 }\nSetter = func() { gx = 5 }", "t")
        self.assertEqual(env.call("Twice", 4), 8)
        self.assertIsNone(env.call("Setter"))  # assignments evaluate to undefined
        self.assertEqual(env.globals["gx"], 5)
        self.assertIsNone(ev("let y = 0\nreturn do { y = 5 }"))

    def test_top_level_return(self):
        env = cs.ModEnv({})
        self.assertEqual(env.run_file("a = 1\nreturn 7\nb = 2", "t"), 7)
        self.assertNotIn("b", env.globals)
        self.assertIsNone(cs.ModEnv({}).run_file("if true { return undefined }\nx = 1", "t"))

    def test_bare_return(self):
        env = cs.ModEnv({})
        env.run_file("F = func() { if true { return } }\nG = func() {\n  return\n  5\n}", "t")
        self.assertIsNone(env.call("F"))
        self.assertEqual(env.call("G"), 5)  # newlines are not significant

    def test_break_continue_outside_loop_are_syntax_errors(self):
        for src in ("break", "if true { continue }", "while true { F = func() { break } }"):
            with self.subTest(src=src), self.assertRaises(cs.CatspeakSyntaxError):
                ev(src)


class ReferenceSemanticsTests(unittest.TestCase):
    def test_array_aliasing(self):
        env = make_env()
        env.run_file("a = [1, 2]\nb = a\nb[0] = 5\nArrayPush(b, 9)", "t")
        self.assertIs(env.globals["a"], env.globals["b"])
        self.assertEqual(env.globals["a"], [5, 2, 9])

    def test_struct_aliasing_through_calls(self):
        env = make_env()
        env.run_file("s = { x : 0 }\nBump = func(t) { t.x += 1 }\nBump(s)\nBump(s)", "t")
        self.assertEqual(env.globals["s"]["x"], 2)
        s = env.globals["s"]
        env.call("Bump", s)
        self.assertEqual(s["x"], 3)
        self.assertIsInstance(s, cs.CatStruct)

    def test_struct_literal_keys_and_order(self):
        s = expr('{ b : 1, "a key" : 2, c : 3, }')
        self.assertEqual(list(s.keys()), ["b", "a key", "c"])
        self.assertEqual(expr("[1, 2, ]"), [1, 2])

    def test_struct_index_and_member(self):
        self.assertEqual(ev('s = {}\ns["k"] = 1\ns.k2 = 2\nreturn s["k"] + s.k2 + s["k2"]'), 5)

    def test_array_writes(self):
        env = cs.ModEnv({})
        env.run_file('a = []\na[0] = "x"\na[1] = "y"\na[0] = "z"', "t")
        self.assertEqual(env.globals["a"], ["z", "y"])
        for src in ("a = [1]\na[2] = 0", "a = [1]\na[-1] = 0", "a = [1]\na[0.5] = 0", 'a = [1]\na["0"] = 0'):
            with self.subTest(src=src), self.assertRaises(cs.CatspeakError):
                ev(src)

    def test_array_reads(self):
        self.assertEqual(expr("[10, 20][1]"), 20)
        for text in ("[1][1]", "[1][-1]", "[1][0.5]", "[1][undefined]"):
            with self.subTest(expr=text), self.assertRaises(cs.CatspeakError):
                expr(text)


class ScopingTests(unittest.TestCase):
    def test_func_cannot_read_enclosing_top_level_let(self):
        env = cs.ModEnv({})
        env.run_file("let count = 0\nF = func() { return count }", "t")
        with self.assertRaises(cs.CatspeakError) as cm:
            env.call("F")
        self.assertIn("unknown variable 'count'", str(cm.exception))
        self.assertEqual(cm.exception.line, 2)

    def test_func_cannot_read_enclosing_function_locals(self):
        for name in ("p", "q"):
            src = (
                "Outer = func(p) {\n"
                "    let q = 1\n"
                "    let inner = func() { return %s }\n"
                "    return inner()\n"
                "}\n" % name
            )
            env = cs.ModEnv({})
            env.run_file(src, "t")
            with self.subTest(name=name):
                with self.assertRaises(cs.CatspeakError) as cm:
                    env.call("Outer", 5)
                self.assertIn("unknown variable '%s'" % name, str(cm.exception))

    def test_callbacks_share_mod_globals(self):
        env = make_env()
        env.run_file(
            "hits = 0\n"
            'EventAssignFunction("enter_hub", func() {\n'
            "    hits += 1\n"
            "})\n"
            "GetHits = func() { return hits }\n",
            "t",
        )
        fire(env, "enter_hub")
        fire(env, "enter_hub")
        self.assertEqual(env.globals["hits"], 2)
        self.assertEqual(env.call("GetHits"), 2)

    def test_assignment_without_let_in_callback_creates_mod_global(self):
        env = make_env()
        env.run_file(
            'EventAssignFunction("ev", func() { created_later = "hello" })\n'
            "Read = func() { return created_later }\n",
            "t",
        )
        with self.assertRaises(cs.CatspeakError):
            env.call("Read")
        fire(env, "ev")
        self.assertEqual(env.call("Read"), "hello")
        self.assertEqual(env.globals["created_later"], "hello")

    def test_top_level_let_is_not_a_mod_global(self):
        env = cs.ModEnv({})
        env.run_file("let secret = 1\nmod_var = 2\nF = func() { return secret }", "a.script")
        self.assertNotIn("secret", env.globals)
        self.assertEqual(env.globals["mod_var"], 2)
        with self.assertRaises(cs.CatspeakError) as cm:
            env.call("F")
        self.assertIn("unknown variable 'secret'", str(cm.exception))
        with self.assertRaises(cs.CatspeakError):
            env.run_file("return secret", "b.script")
        self.assertEqual(env.run_file("return mod_var", "b.script"), 2)

    def test_locals_are_not_hoisted(self):
        env = make_env()
        with self.assertRaises(cs.CatspeakError) as cm:
            env.run_file("show(my_var)\nlet my_var = 2", "t")
        self.assertIn("unknown variable 'my_var'", str(cm.exception))

    def test_lets_are_block_scoped(self):
        env = cs.ModEnv({})
        env.run_file("let x = 1\nif true { let x = 2\n inner = x }\nouter = x", "t")
        self.assertEqual((env.globals["inner"], env.globals["outer"]), (2, 1))
        env.run_file("let y = 1\nif true { y = 2 }\nz = y", "t")
        self.assertEqual(env.globals["z"], 2)
        self.assertNotIn("y", env.globals)  # assigned the outer-block local
        with self.assertRaises(cs.CatspeakError):
            ev("if true { let t = 1 }\nreturn t")
        self.assertEqual(ev("let a = 1\nlet a = a + 1\nreturn a"), 2)  # redeclare allowed

    def test_loop_body_lets_are_fresh_each_iteration(self):
        src = """
        let i = 0
        let seen = []
        while i < 3 {
            let fresh
            seen[i] = fresh
            fresh = i
            i += 1
        }
        return seen
        """
        self.assertEqual(ev(src), [None, None, None])

    def test_files_share_namespace_and_functions_bind_to_theirs(self):
        env = cs.ModEnv({})
        env.run_file("shared = 1", "a.script")
        env.run_file("shared += 1\nGetShared = func() { return shared }", "b.script")
        self.assertEqual(env.call("GetShared"), 2)
        ns = {}
        env.run_file("x = 1\nGetX = func() { return x }", "c.script", namespace=ns)
        self.assertIn("x", ns)
        self.assertNotIn("x", env.globals)
        self.assertEqual(env.call(ns["GetX"]), 1)

    def test_missing_args_are_undefined_extra_ignored(self):
        env = cs.ModEnv({})
        env.run_file("F = func(a, b) { return [a, b] }\nr = F(1)", "t")
        self.assertEqual(env.globals["r"], [1, None])
        self.assertEqual(env.call("F", 1, 2, 3), [1, 2])

    def test_lookup_order_and_builtin_shadowing(self):
        builtins = {"X": "builtin", "fa_center": 1}
        env = cs.ModEnv(builtins)
        env.globals["X"] = "global"
        env.run_file('a = X\nF = func() { let X = "local"\n return X }\nc = fa_center', "t")
        self.assertEqual(env.globals["a"], "global")
        self.assertEqual(env.call("F"), "local")
        self.assertEqual(env.globals["c"], 1)
        # assigning a builtin's name without let creates a shadowing mod global
        env.run_file("fa_center = 2\nd = fa_center", "t")
        self.assertEqual((env.globals["fa_center"], env.globals["d"]), (2, 2))
        self.assertEqual(builtins["fa_center"], 1)


class StrictErrorTests(unittest.TestCase):
    def test_string_plus_number(self):
        for text in ('"a" + 1', '1 + "a"', '"a" + undefined', "undefined + 1"):
            with self.subTest(expr=text), self.assertRaises(cs.CatspeakError):
                expr(text)
        with self.assertRaises(cs.CatspeakError) as cm:
            expr('"Count: " + 5')
        self.assertIn("String()", str(cm.exception))
        with self.assertRaises(cs.CatspeakError):
            expr('"a" - "b"')

    def test_missing_struct_key(self):
        with self.assertRaises(cs.CatspeakError) as cm:
            ev("s = { a : 1 }\nreturn s.b")
        self.assertIn("'b'", str(cm.exception))
        with self.assertRaises(cs.CatspeakError):
            ev('s = { a : 1 }\nreturn s["b"]')
        with self.assertRaises(cs.CatspeakError):
            ev("s = { n : 1 }\ns.m += 1")
        # opt-out for mods that rely on GML's missing-key -> undefined
        self.assertIsNone(ev('s = {}\nreturn s["b"]', strict_missing_keys=False))
        self.assertIsNone(ev("s = {}\nreturn s.b", strict_missing_keys=False))

    def test_member_of_non_struct(self):
        for src in ("x = undefined\nreturn x.y", "return (5).y", 'x = undefined\nx.y = 1', 'return "s"[0]'):
            with self.subTest(src=src), self.assertRaises(cs.CatspeakError):
                ev(src)
        with self.assertRaises(cs.CatspeakError):
            ev("s = {}\ns[1] = 2")  # struct keys must be strings

    def test_unknown_variable(self):
        with self.assertRaises(cs.CatspeakError) as cm:
            ev("x = 1\ny = nope + 1")
        self.assertIn("unknown variable 'nope'", str(cm.exception))

    def test_strict_conditions(self):
        for src in (
            "if undefined { }",
            'while "s" { }',
            "return undefined and true",
            "return true and undefined",
            "return ![1]",
            "if {} { }",
            "return 1 xor undefined",
        ):
            with self.subTest(src=src), self.assertRaises(cs.CatspeakError):
                ev(src)
        self.assertEqual(expr("if 0.6 { 1 } else { 0 }"), 1)
        self.assertEqual(expr("if 0.5 { 1 } else { 0 }"), 0)

    def test_and_or_short_circuit_and_yield_bools(self):
        self.assertIs(expr("1 and 2"), True)
        self.assertIs(expr("0 or 0"), False)
        self.assertIs(expr("false and undefined"), False)
        self.assertIs(expr("true or undefined"), True)
        self.assertIs(expr("true xor false"), True)

    def test_calling_non_function(self):
        with self.assertRaises(cs.CatspeakError) as cm:
            ev("let n = undefined\nn()")
        self.assertIn("not a function", str(cm.exception))
        with self.assertRaises(cs.CatspeakError):
            ev('x = "f"\nx(1)')

    def test_syntax_errors(self):
        for src in ("x = (1 + 2", "if x {", "}", "x = [1, 2", "F = func(a, a) { }", "let = 1", "a.1"):
            with self.subTest(src=src), self.assertRaises(cs.CatspeakSyntaxError):
                cs.parse(src, "t")

    def test_errors_carry_file_and_line(self):
        env = cs.ModEnv({})
        with self.assertRaises(cs.CatspeakError) as cm:
            env.run_file("a = 1\n\nb = missing\n", "loc.script")
        self.assertEqual((cm.exception.file, cm.exception.line), ("loc.script", 3))
        self.assertIn("loc.script:3", str(cm.exception))
        with self.assertRaises(cs.CatspeakSyntaxError) as cm:
            cs.parse("a = 1\nb = (2 +\n", "syn.script")
        self.assertEqual(cm.exception.file, "syn.script")
        self.assertEqual(cm.exception.line, 3)

    def test_error_trace_names_call_chain(self):
        env = cs.ModEnv({})
        env.run_file("Inner = func() { return 1 + undefined }\nOuter = func() {\n  return Inner()\n}", "m.script")
        with self.assertRaises(cs.CatspeakError) as cm:
            env.call("Outer")
        self.assertEqual(cm.exception.line, 1)
        self.assertTrue(any("Inner" in t and "m.script:3" in t for t in cm.exception.trace))


class HostApiTests(unittest.TestCase):
    def test_builtins_receive_env_and_store_callbacks(self):
        env = make_env()
        env.run_file(
            'EventAssignFunction("dialogue_started", func(_npc, _speaker_id) {\n'
            "    last = _speaker_id\n"
            "    return _npc.name\n"
            "})\n",
            "t",
        )
        self.assertIs(env.seen_envs[0], env)
        (cb,) = env.events["dialogue_started"]
        self.assertIsInstance(cb, cs.CatFunction)
        self.assertEqual(env.call(cb, cs.CatStruct(name="Bob"), "bar"), "Bob")
        self.assertEqual(env.globals["last"], "bar")
        self.assertEqual(cb({"name": "Ann"}, "medic"), "Ann")  # direct call, plain dict as struct

    def test_builtin_return_values_are_normalized(self):
        env = cs.ModEnv({"Five": lambda env: 5, "GetDict": lambda env: {"k": 3}})
        result = env.run_file("return [Five(), GetDict().k]", "t")
        self.assertEqual(result, [5.0, 3])
        self.assertIsInstance(result[0], float)

    def test_builtin_errors_get_location(self):
        def Boom(env):
            raise cs.CatspeakError("ItemGet: unknown item")

        def Bug(env):
            raise ValueError("mock bug")

        env = cs.ModEnv({"Boom": Boom, "Bug": Bug})
        with self.assertRaises(cs.CatspeakError) as cm:
            env.run_file("x = 1\nBoom()", "b.script")
        self.assertEqual((cm.exception.file, cm.exception.line), ("b.script", 2))
        with self.assertRaises(ValueError) as cm2:
            env.run_file("Bug()", "b.script")
        self.assertTrue(any("b.script:1" in note for note in getattr(cm2.exception, "__notes__", [])))

    def test_reentrant_script_execute(self):
        files = {
            "core.script": "CoreValue = func() { return 42 }\nlet core_local = 1",
            "bad.script": "x = 1\ny = oops",
        }
        env = cs.ModEnv({"ScriptExecute": lambda env, name: env.run_file(files[name], name)})
        self.assertEqual(env.run_file('ScriptExecute("core.script")\nreturn CoreValue()', "init.script"), 42)
        with self.assertRaises(cs.CatspeakError) as cm:
            env.run_file('ScriptExecute("bad.script")', "init.script")
        self.assertEqual((cm.exception.file, cm.exception.line), ("bad.script", 2))
        self.assertTrue(any("init.script:1" in t for t in cm.exception.trace))

    def test_call_api(self):
        env = cs.ModEnv({})
        env.run_file("Add = func(a, b) { return a + b }", "t")
        self.assertEqual(env.call("Add", 2, 3), 5)
        self.assertIsInstance(env.call("Add", 2, 3), float)
        self.assertEqual(env.globals["Add"].name, "Add")
        with self.assertRaises(cs.CatspeakError):
            env.call("NoSuchFunction")
        with self.assertRaises(cs.CatspeakError):
            env.call(5)

    def test_load_does_not_run(self):
        env = cs.ModEnv({})
        fn = env.load("ran = true\nreturn 3", "lazy.script")
        self.assertNotIn("ran", env.globals)
        self.assertEqual(env.call(fn), 3)
        self.assertIs(env.globals["ran"], True)

    def test_run_file_from_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "init.script")
            with open(path, "w", encoding="utf-8-sig") as handle:
                handle.write("-- bom + path\nloaded = true\nx = nope\n")
            env = cs.ModEnv({})
            with self.assertRaises(cs.CatspeakError) as cm:
                env.run_file(path)
            self.assertEqual((cm.exception.file, cm.exception.line), (path, 3))
            self.assertIs(env.globals["loaded"], True)
        with self.assertRaises(FileNotFoundError):
            cs.ModEnv({}).run_file("does_not_exist.script")


class StepBudgetTests(unittest.TestCase):
    def test_infinite_loop_fails_fast(self):
        with self.assertRaises(cs.StepBudgetExceeded) as cm:
            ev("x = 0\nwhile true { x += 1 }", step_budget=1000)
        self.assertIsInstance(cm.exception, cs.CatspeakError)
        self.assertEqual(cm.exception.line, 2)

    def test_default_budget_aborts_infinite_loop(self):
        with self.assertRaises(cs.StepBudgetExceeded):
            cs.ModEnv({}).run_file("while true { }", "t")

    def test_budget_not_reset_by_reentrant_builtin_calls(self):
        # a builtin calling back into Catspeak (env.call) must not reset the budget
        calls = []

        def Dispatch(env, fn):
            calls.append(1)
            if len(calls) > 5000:  # tripwire: fail instead of hanging if the guard breaks
                raise AssertionError("step budget was reset by a re-entrant env.call")
            return env.call(fn)

        env = cs.ModEnv({"Dispatch": Dispatch}, step_budget=1000)
        with self.assertRaises(cs.StepBudgetExceeded):
            env.run_file("Tick = func() { }\nwhile true { Dispatch(Tick) }", "t")

    def test_infinite_loop_in_callback(self):
        env = make_env(step_budget=500)
        env.run_file('EventAssignFunction("draw_gui", func() { while true { } })', "t")
        with self.assertRaises(cs.StepBudgetExceeded):
            fire(env, "draw_gui")

    def test_budget_resets_per_outermost_entry(self):
        env = cs.ModEnv({}, step_budget=1000)
        env.run_file("Work = func() { let i = 0\n while i < 100 { i += 1 } }", "t")
        for _ in range(50):
            env.call("Work")
        self.assertLess(env.steps, 1000)

    def test_runaway_recursion(self):
        with self.assertRaises(cs.CatspeakError) as cm:
            ev("F = func() { return F() }\nF()")
        self.assertIn("call depth", str(cm.exception))


class UnsupportedConstructTests(unittest.TestCase):
    def test_with_new_self_parse_but_raise_at_runtime(self):
        cs.parse("with (s) { x += 5 }\nlet a = new Foo(1)\nlet b = self.item", "t")
        for src in ("s = {}\nwith (s) { x += 5 }", "Foo = 1\nlet a = new Foo(1)", "let b = self.item"):
            with self.subTest(src=src), self.assertRaises(NotImplementedError):
                ev(src)


class ConformanceTests(unittest.TestCase):
    """Real Workshop mods must parse (not run)."""

    def test_reference_workshop_scripts_parse(self):
        paths = [
            os.path.join(WORKSHOP, "3856685588", "init.script"),
            os.path.join(WORKSHOP, "3856293730", "init.script"),
        ]
        stack_all = os.path.join(WORKSHOP, "3854767360")
        found = sorted(glob.glob(os.path.join(stack_all, "**", "*.script"), recursive=True))
        paths += found or [os.path.join(stack_all, "init.script")]
        if not any(os.path.isfile(p) for p in paths):
            self.skipTest("reference Workshop scripts not found under %s (ZERO Sievert Workshop items not installed)" % WORKSHOP)
        for path in paths:
            with self.subTest(script=os.path.relpath(path, WORKSHOP)):
                if not os.path.isfile(path):
                    self.skipTest("missing reference script %s" % path)
                with open(path, encoding="utf-8-sig") as handle:
                    program = cs.parse(handle.read(), path)
                self.assertGreater(len(program.statements), 0)


if __name__ == "__main__":
    unittest.main()
