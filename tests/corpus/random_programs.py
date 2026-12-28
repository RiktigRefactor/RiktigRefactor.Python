"""Makes programs of the constructs that broke the refactorings in adversarial passes; see docs/corpus.md."""

from __future__ import annotations

import ast
import io
import keyword
import random
import tokenize
from collections.abc import Callable

from corpus_format import Attack, Program

METHODS = ("total", "size", "make")
NUMBERS = ("a", "b", "c")
OPERATORS = ("+", "-", "*", "|", "&", "^")
COMPARISONS = ("<", "<=", "==", "!=", ">", ">=")
ATTACKS_PER_PROGRAM = 24
NEW_NAMES = ("fresh", "fresh", "_", "print", "sum", "run")
STATEMENT_LIMIT = 3
"""In one block."""

PRELUDE = """\
import contextlib


def log(value, *more):
    print("log", value, *more)
    return value


@contextlib.contextmanager
def entered(value):
    print("enter", value)
    try:
        yield value
    finally:
        print("leave", value)


class Number:
    def __init__(self, value):
        self.value = value

    def __add__(self, other):
        print("add", self.value)
        return self.value + int(other)

    def __radd__(self, other):
        print("radd", self.value)
        return int(other) + self.value

    def __bool__(self):
        print("bool", self.value)
        return self.value > 1

    def __int__(self):
        return self.value


"""


def indented(lines: list[str]) -> list[str]:
    return ["    " + line for line in lines]


class ProgramWriter:
    def __init__(self, seed: str) -> None:
        self._random = random.Random(seed)
        self._classes: list[str] = []
        self._kinds: dict[str, str] = {}
        self._classes_are_closed = self._random.random() < 0.4
        """Whether nothing but calls and `Class.name` uses the classes, as some refactorings need."""
        self._depth = 0
        self._loops = 0
        self._is_generator = False
        self._labels = 0

    def write(self) -> dict[str, bytes]:
        chance = self._random.random
        self._kinds = {
            method: self._random.choice(("plain", "plain", "static", "class"))
            for method in METHODS
        }
        classes = self._class_lines()
        # First, so that nothing can call them before they are defined.
        helpers = self._helper("twice") + self._helper("mixed") + self._pair()
        prelude = "\n".join(helpers) + PRELUDE
        functions: list[str] = []
        for name in ("run", "work"):
            functions += self._function(name)
        calls = self._calls()
        if chance() < 0.4:
            shop = "\n".join(classes) + "\n"
            how = self._random.choice(
                (
                    f"from shop import {', '.join(self._classes)}",
                    "from shop import *",
                    f"import shop\n{self._aliases('shop')}",
                )
            )
            main = how + "\n" + prelude + "\n".join(functions + calls) + "\n"
            return {"main.py": main.encode(), "shop.py": shop.encode()}
        main = prelude + "\n".join(classes + functions + calls) + "\n"
        return {"main.py": main.encode()}

    def _aliases(self, module: str) -> str:
        return "\n".join(f"{name} = {module}.{name}" for name in self._classes)

    # Classes

    def _class_lines(self) -> list[str]:
        lines = ["LIMIT = 3", "", ""]
        for name in ("Item", "Order", "Special")[: self._random.randint(1, 3)]:
            bases = [] if self._classes_are_closed else self._classes
            base = self._random.choice([*bases, ""])
            is_new = base == ""
            lines += [f"class {name}({base}):" if base else f"class {name}:"]
            body = ["LIMIT = " + str(self._random.randint(1, 5))]
            if is_new:
                body += ["", "def __init__(self, n):", "    self.n = n"]
                body += ["    self.items = [n, n + 1, n + 2]"]
            for method in METHODS:
                if is_new or self._random.random() < 0.5:
                    body += ["", *self._method(name, base, method)]
            if is_new:
                body += ["", "@property", "def half(self):"]
                body += ["    " + self._random.choice(self._bodies_of_half())]
            lines += [*indented(body), "", ""]
            self._classes.append(name)
        return lines

    def _bodies_of_half(self) -> tuple[str, ...]:
        return ("return self.n // 2", "return print('half') or self.n // 2")

    def _method(self, class_name: str, base: str, method: str) -> list[str]:
        later = METHODS[METHODS.index(method) + 1 :]
        kind = self._kinds[method]
        choices = ["x + 1", "x * 2"]
        if not self._classes_are_closed:
            choices += [f"{class_name}.LIMIT + x"] * 2
        if kind == "plain":
            choices += ["self.n + x", "self.half - x", "self.items[x % 3]"]
            choices += [f"self.{other}(x)" for other in later]
            choices += [
                f"{class_name}.{other}(self, x)"
                for other in later
                if self._kinds[other] == "plain" and not self._classes_are_closed
            ]
        if kind == "class":
            choices += ["cls.LIMIT - x"]
            choices += [f"cls.{o}(x)" for o in later if self._kinds[o] != "plain"]
        if base and kind != "static":
            choices += [f"super().{method}(x) + 1"] * 2
        header = {
            "plain": [f"def {method}(self, x):"],
            "static": ["@staticmethod", f"def {method}(x):"],
            "class": ["@classmethod", f"def {method}(cls, x):"],
        }[kind]
        body = [f"y = {self._random.choice(choices)}"]
        body += [f"print({class_name + '-' + method!r}, y)"] * (
            self._random.random() < 0.4
        )
        return [*header, *indented([*body, "return y"])]

    # Functions

    def _helper(self, name: str) -> list[str]:
        """A function that is worth inlining."""
        body = self._random.choice(
            (
                ["return p + q"],
                ["return q - p"],
                ["return p if q else 0"],
                ["r = log(p)", "return r * q"],
                ["if p > q:", "    r = p", "else:", "    r = q", "return r"],
                ["if p:", "    return q", "return p + 1"],
                ["for r in range(2):", "    p += r * q", "return p"],
                ["log(q)", "return p, q"],
                ["print('only prints', p)"],
            )
        )
        default = self._random.choice(("", "=2"))
        return [f"def {name}(p, q{default}):", *indented(body), "", ""]

    def _pair(self) -> list[str]:
        """A function with a returned value that no call reads."""
        first = self._random.choice(("a + b", "a", "log(a)"))
        second = self._random.choice(("b", "'text'", "LIMIT", "a * 2"))
        body = [f"first = {first}", f"second = {second}"]
        if self._random.random() < 0.4:
            body += ["if a == b:", "    return first, 0"]
        return ["def pair(a, b):", *indented([*body, "return first, second"]), "", ""]

    def _function(self, name: str) -> list[str]:
        self._is_generator = self._random.random() < 0.2
        self._depth = 0
        body: list[str] = []
        if self._random.random() < 0.2:
            body.append("global LIMIT")
        body += ["c = 0", "late = []"]
        for _ in range(self._random.randint(3, 6)):
            body += self._statement()
        if self._is_generator:
            body.append("yield " + self._value())
        body.append("return a, b, c, [each() for each in late], ys")
        return [f"def {name}(o, a, b, ys):", *indented(body), "", ""]

    def _block(self) -> list[str]:
        self._depth += 1
        lines: list[str] = []
        for _ in range(self._random.randint(1, STATEMENT_LIMIT)):
            lines += self._statement()
        self._depth -= 1
        return indented(lines)

    def _statement(self) -> list[str]:
        simple = self._random.random() < 0.55 or self._depth >= 3
        return self._simple_statement() if simple else self._compound_statement()

    def _simple_statement(self) -> list[str]:
        name = self._random.choice(NUMBERS)
        other = self._random.choice(NUMBERS)
        function = self._random.choice(("twice", "mixed"))
        value = self._value()
        choices = [
            f"{name} = {value}",
            f"{name} = {value}",
            f"{name} += {value}",
            f"{name}: int = {value}",
            f"{name} = {other} = {value}",
            f"{name}, {other} = {value}, {self._value()}",
            f"{name}, *rest = ys",
            f"{name} = {function}({other}, {self._random.randint(0, 3)})",
            f"{name} = {function}({other}, {name})",
            f"print({function}({name}, {other}))",
            f"print({value})",
            f"print({value}, {self._value()})",
            f"log({value})",
            f"o.n = {value}",
            f"o.items[0] = {value}",
            f"ys = ys + [{value}]",
            f"ys.append({value})",
            f"late.append(lambda: {name})",
            f"late.append(lambda {name}={name}: {name} + {other})",
            f"assert {self._condition()}",
            f"del {name}\n{name} = {value}",
            f"if ({name} := {value}): print({name})",
            "pass",
        ]
        if self._is_generator:
            choices += [f"yield {value}", f"{name} = (yield {value}) or 1"] * 2
        if self._depth:
            choices += [f"return {value}", "raise ValueError(a)"]
        if self._loops:
            choices += ["break", "continue"] * 2
        return self._random.choice(choices).split("\n")

    def _compound_statement(self) -> list[str]:
        name = self._random.choice(NUMBERS)
        kind = self._random.choice(
            ("if", "if", "if", "for", "for", "while", "try", "finally", "with")
            + ("def", "nonlocal", "match", "nested if", "alike", "chain", "choice")
            + ("pair", "constant")
        )
        if kind == "if":
            return self._if()
        if kind == "nested if":
            inner = self._random.choice(("a", "o.half", "Number(b)", "ys"))
            lines = [f"if {self._condition()}:", f"    if {inner}:"]
            return lines + indented(self._block())
        if kind == "alike":
            shared = self._simple_statement()
            lines = [f"if {self._condition()}:", *self._block(), *indented(shared)]
            return [*lines, "else:", *self._block(), *indented(shared)]
        if kind == "chain":
            numbers = self._random.sample(range(4), 2)
            tests = [f"if {name} == {number}:" for number in numbers]
            return [line for test in tests for line in (test, *self._block())]
        if kind == "choice":
            lines = [f"if {self._condition()}:", f"    {name} = {self._value()}"]
            lines += ["else:", f"    {name} = {self._value()}"]
            return [*lines, f"return {name}"] if self._depth else lines
        if kind == "pair":
            two = f"{name}, unread = pair({self._value()}, {self._value()})"
            return [two]
        if kind == "constant":
            test = self._random.choice(
                ("True and {}", "{} and False", "False or {}", "{} or True", "True")
            ).format(self._condition())
            return [f"if {test}:", *self._block(), "else:", *self._block()]
        if kind in {"for", "while"}:
            header = self._random.choice(
                (f"for {name} in ys[:3]:", "for i in range(2):", "for i in (1, 2, 3):")
            )
            if kind == "while":
                self._labels += 1
                counter = f"turn{self._labels}"
                header = f"while {counter} < 2:"
            self._loops += 1
            block = self._block()
            self._loops -= 1
            if kind == "while":
                block = [f"    {counter} += 1", *block]
            lines = [header, *block]
            if self._random.random() < 0.25:
                lines += ["else:", *self._block()]
            return [f"{counter} = 0", *lines] if kind == "while" else lines
        if kind == "try":
            caught = self._random.choice(
                ("ValueError", "Exception", "(TypeError, ValueError)")
            )
            caught += self._random.choice(("", f" as {name}", " as error"))
            lines = ["try:", *self._block(), f"except {caught}:", *self._block()]
            if self._random.random() < 0.3:
                lines += ["finally:", *self._block()]
            return lines
        if kind == "finally":
            return ["try:", *self._block(), "finally:", *self._block()]
        if kind == "with":
            manager = self._random.choice(
                ("entered({})", "contextlib.nullcontext({})")
            ).format(self._value())
            if self._random.random() < 0.2:
                manager = "contextlib.suppress(ValueError)"
                return [f"with {manager}:", *self._block()]
            target = self._random.choice(("", f" as {name}"))
            return [f"with {manager}{target}:", *self._block()]
        self._labels += 1
        function = f"inner{self._labels}"
        if kind == "def":
            lines = [f"def {function}(p={name}):", f"    return p + {self._value()}"]
            return [*lines, f"{name} = {function}({self._value()})"]
        if kind == "nonlocal":
            return [
                f"def {function}():",
                f"    nonlocal {name}",
                f"    {name} = {self._value()}",
                f"{function}()",
            ]
        pattern = self._random.choice(
            ("[{}, *_]", "[_, {}]", "[1, _, *_] | [_, 1]", "[*_] if a", "{}")
        ).format(name)
        lines = [f"case {pattern}:", *self._block()]
        if pattern != name:
            lines += ["case _:", *self._block()]
        return ["match ys:", *indented(lines)]

    def _if(self) -> list[str]:
        lines = [f"if {self._condition()}:", *self._block()]
        if self._random.random() < 0.35:
            lines += [f"elif {self._condition()}:", *self._block()]
        if self._random.random() < 0.5:
            lines += ["else:", *self._block()]
        return lines

    # Expressions

    def _condition(self) -> str:
        name = self._random.choice(NUMBERS)
        return self._random.choice(
            (
                f"{name} == {self._random.randint(0, 3)}",
                f"{name} == 1 and {self._value()} > 2",
                f"{name} != 2 or {self._value()} > 2",
                f"not {name}",
                f"{name} and Number(b)",
                f"True and {name}",
                f"{name} in ys",
                f"{self._value()} {self._random.choice(COMPARISONS)} {self._value()}",
                f"1 < {name} < {self._value()}",
                name,
                "ys",
            )
        )

    def _value(self, depth: int = 0) -> str:
        """An expression that is a number, unless it raises."""
        name = self._random.choice((*NUMBERS, *NUMBERS, "LIMIT", "o.n"))
        if depth > 1 or self._random.random() < 0.3:
            return self._random.choice((name, name, str(self._random.randint(0, 9))))
        one = self._value(depth + 1)
        two = self._value(depth + 1)
        operator = self._random.choice(OPERATORS)
        class_name = self._random.choice(self._classes)
        method = self._random.choice(METHODS)
        return self._random.choice(
            (
                f"{one} {operator} {two}",
                f"({one} {operator} {two}) * {name}",
                f"-({one})",
                f"log({one})",
                f"(log({one}) + log({two}))",
                f"o.{method}({one})",
                f"o.{method}(x={one})",
                f"{class_name}({one}).{method}({two})",
                "o.half",
                f"o.items[{name} % 3]",
                f"(o.items[1] + {one})",
                "ys[0]",
                "len(ys)",
                f"twice({one}, {two})",
                f"twice(q={one}, p={two})",
                f"mixed({one}, {two})",
                f"({one} if {name} else {two})",
                f"({name} and {one})",
                f"({name} or {one})",
                f"(Number({name}) + {one})",
                f"sum(each * {name} for each in ys)",
                f"[each + {one} for each in (1, 2)][0]",
                f"(lambda p: p + {name})({one})",
                f"len(f'{{{name}}}{{{one}}}')",
                f"max({one}, {two})",
                f"int({one} {self._random.choice(COMPARISONS)} {two})",
            )
        )

    # What runs

    def _calls(self) -> list[str]:
        lines = []
        for name in ("run", "work"):
            for a, b in ((0, 1), (1, 2), (3, 0)):
                class_name = self._random.choice(self._classes)
                lines += [
                    f"thing = {class_name}({a + b})",
                    "try:",
                    f"    result = {name}(thing, {a}, {b}, [1, {b}])",
                    "    print(list(result) if hasattr(result, 'send') else result)",
                    "except Exception as error:",
                    "    print(type(error).__name__)",
                ]
        for class_name in self._classes:
            method = self._random.choice(METHODS)
            is_plain = self._kinds[method] == "plain"
            lines.append(f"thing = {class_name}(4)")
            uses = [
                f"print(thing.{method}(1), thing.half, thing.LIMIT)",
            ]
            if not self._classes_are_closed:
                uses += [
                    f"print({class_name}.{method}({'thing, ' * is_plain}2))",
                    f"bound = thing.{method}\nprint(bound(2))",
                    f"print(getattr(thing, {method!r})(3))",
                    f"print(type(thing)(5).{method}(3))",
                    f"print({class_name}.mro()[0](5).{method}(3))",
                ]
            lines.append(self._random.choice(uses))
        return lines


def random_attacks(files: dict[str, bytes], chooser: random.Random) -> list[Attack]:
    attacks = []
    for _ in range(ATTACKS_PER_PROGRAM):
        file = chooser.choice(sorted(files))
        text = files[file].decode()
        arguments = _random_attack(text, ast.parse(text), chooser)
        if arguments is not None:
            command, *options = arguments
            in_file = [] if file == "main.py" else ["--file", file]
            attacks.append(Attack([command, *in_file, *options]))
    return attacks


def _random_attack(
    text: str, tree: ast.Module, chooser: random.Random
) -> list[str] | None:
    chosen = chooser.random()
    if chosen < 0.2:
        return _attack_on_a_name(text, chooser)
    if chosen < 0.4:
        return _attack_on_an_expression(tree, chooser)
    if chosen < 0.55:
        return _attack_on_statements(tree, chooser)
    if chosen < 0.75:
        return _attack_on_a_function(tree, chooser)
    return _attack_on_a_fitting_place(tree, chooser)


def _attack_on_a_fitting_place(
    tree: ast.Module, chooser: random.Random
) -> list[str] | None:
    """A place that has at least the shape that the refactoring asks for."""
    name = chooser.choice(sorted(FITTING_PLACES))
    fits = FITTING_PLACES[name]
    places = [
        place
        for node in ast.walk(tree)
        for block in _blocks_of(node)
        for before, statement in zip([None, *block], block)
        for place in [fits(before, statement)]
        if place is not None
    ]
    if not places:
        return None
    place = chooser.choice(places)
    if name == "replace-condition-with-known-value":
        return [name, "--range", _range(place, place)]
    options = []
    if name == "introduce-empty-conditional":
        options = ["--condition", chooser.choice(("a == 1", "b != 2", "not a", "c"))]
    if name == "remove-unused-returned-value":
        options = chooser.choice(([], ["--allow-earlier-release"]))
    if name == "split-variable":
        options = ["--new-name", "fresh"]
    return [name, "--at", f"{place.lineno}:{place.col_offset + 1}", *options]


def _blocks_of(node: ast.AST) -> list[list[ast.stmt]]:
    blocks = [getattr(node, name, None) for name in ("body", "orelse", "finalbody")]
    return [block for block in blocks if isinstance(block, list) and block]


def _if_with(
    fits: Callable[[ast.If], bool],
) -> Callable[[ast.stmt | None, ast.stmt], ast.AST | None]:
    return lambda _, node: node if isinstance(node, ast.If) and fits(node) else None


def _assigned_name(_: ast.stmt | None, node: ast.stmt) -> ast.AST | None:
    is_plain = isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
    return node if is_plain else None


def _returned_name(before: ast.stmt | None, node: ast.stmt) -> ast.AST | None:
    is_name = isinstance(node, ast.Return) and isinstance(node.value, ast.Name)
    return node.value if is_name and isinstance(before, ast.If) else None


def _value_in_a_returned_tuple(_: ast.stmt | None, node: ast.stmt) -> ast.AST | None:
    is_tuple = isinstance(node, ast.Return) and isinstance(node.value, ast.Tuple)
    return node.value.elts[node.lineno % len(node.value.elts)] if is_tuple else None


def _is_and(node: ast.expr) -> bool:
    return isinstance(node, ast.BoolOp) and isinstance(node.op, ast.And)


FITTING_PLACES: dict[str, Callable[[ast.stmt | None, ast.stmt], ast.AST | None]] = {
    "chain-exclusive-ifs": _if_with(lambda node: not node.orelse),
    "collapse-else-if": _if_with(
        lambda node: len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If)
    ),
    "consolidate-duplicate-conditional-fragments": _if_with(
        lambda node: bool(node.orelse)
    ),
    "expand-else-if": _if_with(
        lambda node: len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If)
    ),
    "inline-variable": _assigned_name,
    "introduce-empty-conditional": lambda _, node: node,
    "introduce-guard-clause": _if_with(lambda _: True),
    "join-nested-ifs": _if_with(lambda node: isinstance(node.body[0], ast.If)),
    "move-statement-into-branches": lambda before, node: (
        node if isinstance(before, ast.If) else None
    ),
    "remove-dead-assignment": _assigned_name,
    "remove-empty-conditional": _if_with(
        lambda node: isinstance(node.body[0], ast.Pass)
    ),
    "remove-unused-returned-value": _value_in_a_returned_tuple,
    "replace-condition-with-known-value": lambda _, node: (
        node.test if isinstance(node, ast.If) else None
    ),
    "return-from-each-branch": _returned_name,
    "simplify-constant-condition": _if_with(
        lambda node: isinstance(node.test, ast.BoolOp)
    ),
    "split-and-condition": _if_with(lambda node: _is_and(node.test)),
    "split-variable": _assigned_name,
    "unroll-loop": lambda _, node: node if isinstance(node, ast.For) else None,
}


def _attack_on_a_name(text: str, chooser: random.Random) -> list[str]:
    tokens = [
        token
        for token in tokenize.generate_tokens(io.StringIO(text).readline)
        if token.type == tokenize.NAME and not keyword.iskeyword(token.string)
    ]
    # Each name is as likely as another, however often it is used.
    name = chooser.choice(sorted({token.string for token in tokens}))
    token = chooser.choice([token for token in tokens if token.string == name])
    others = sorted({token.string for token in tokens} - {name})
    new_name = chooser.choice((*NEW_NAMES, *chooser.sample(others, 3)))
    if new_name == name:
        new_name = "fresh"
    at = f"{token.start[0]}:{token.start[1] + 1}"
    return ["rename", "--at", at, "--new-name", new_name]


def _range(first: ast.AST, last: ast.AST) -> str:
    start = f"{first.lineno}:{first.col_offset + 1}"
    return f"{start}-{last.end_lineno}:{last.end_col_offset + 1}"


def _attack_on_an_expression(tree: ast.Module, chooser: random.Random) -> list[str]:
    nodes = [
        node
        for function in tree.body
        for node in ast.walk(function)
        if isinstance(node, ast.expr) and not isinstance(node, ast.Starred)
    ]
    selected = ["--range", _range(*[chooser.choice(nodes)] * 2)]
    literals = [node for node in nodes if isinstance(node, ast.Constant)]
    literal = ["--range", _range(*[chooser.choice(literals)] * 2)]
    all_of_them = chooser.choice(([], ["--all"]))
    return chooser.choice(
        (
            ["extract-variable", *selected, "--new-name", "fresh", *all_of_them],
            ["extract-iife", *selected, *all_of_them],
            ["extract-method", *selected, "--new-name", "fresh"],
            ["extract-constant", *literal, "--new-name", "FRESH", *all_of_them],
            ["introduce-parameter", *selected, "--new-name", "fresh"],
            ["extract-generator", *selected],
        )
    )


def _attack_on_statements(tree: ast.Module, chooser: random.Random) -> list[str]:
    blocks = [
        block
        for function in ast.walk(tree)
        if isinstance(function, ast.FunctionDef)
        for node in ast.walk(function)
        for field in ("body", "orelse", "finalbody")
        for block in [getattr(node, field, None)]
        if isinstance(block, list) and block
    ]
    block = chooser.choice(blocks)
    first = chooser.randrange(len(block))
    last = chooser.randrange(first, min(len(block), first + 4))
    selected = ["--range", _range(block[first], block[last])]
    return chooser.choice(
        (
            ["extract-method", *selected, "--new-name", "fresh"],
            ["extract-iife", *selected],
        )
    )


def _attack_on_a_function(tree: ast.Module, chooser: random.Random) -> list[str] | None:
    in_prelude = {"log", "entered", "Number"}
    classes = [
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name not in in_prelude
    ]
    functions = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name not in in_prelude
    ]
    if chooser.random() < 0.3:
        return _attack_on_a_method(classes, chooser)
    if not functions:
        return None
    if chooser.random() < 0.4:
        names = {function.name for function in functions}
        calls = [
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in names - {"run", "work"}
        ]
        everywhere = chooser.choice(([], [], ["--inline-all"]))
        if not calls:
            return None
        return ["inline-function", "--at", _start(chooser.choice(calls)), *everywhere]
    nested = [
        node
        for function in functions
        for node in ast.walk(function)
        if isinstance(node, ast.FunctionDef) and node is not function
    ]
    if nested and chooser.random() < 0.2:
        return ["move-to-module-level", "--at", _name_of(chooser.choice(nested))]
    function = chooser.choice(functions)
    parameter = chooser.choice(function.args.args)
    names = [argument.arg for argument in function.args.args]
    order = chooser.sample(names, len(names))
    at = ["--at", _name_of(function)]
    choices = [
        ["reorder-parameters", *at, "--parameters", *order],
        ["convert-to-instance-method", *at, "--receiver", names[0]],
        ["add-type-annotation", *at],
        ["replace-parameter-with-value", "--at", _start(parameter)],
    ]
    if classes:
        target = chooser.choice(classes).name
        choices.append(["move-static-member", *at, "--target", target])
    return chooser.choice(choices)


def _attack_on_a_method(
    classes: list[ast.ClassDef], chooser: random.Random
) -> list[str] | None:
    methods = [
        node
        for each in classes
        for node in each.body
        if isinstance(node, ast.FunctionDef) and node.name in METHODS
    ]
    if not methods:
        return None
    method = chooser.choice(methods)
    at = ["--at", _name_of(method)]
    decorators = [getattr(node, "id", "") for node in method.decorator_list]
    if "classmethod" in decorators:
        return None
    if decorators:
        others = [each.name for each in classes if method not in each.body]
        return ["move-static-member", *at, "--target", chooser.choice(others or [""])]
    return ["make-method-static", *at]


def _start(node: ast.AST) -> str:
    return f"{node.lineno}:{node.col_offset + 1}"


def _name_of(function: ast.FunctionDef) -> str:
    return f"{function.lineno}:{function.col_offset + len('def ') + 1}"


def random_program(seed: str) -> Program:
    """The same seed gives the same program and the same attacks."""
    program = Program(f"random-{seed}")
    program.files = ProgramWriter(seed).write()
    try:
        program.attacks = random_attacks(
            program.files, random.Random(seed + " attacks")
        )
    except SyntaxError:
        program.attacks = []
    return program
