"""The copy of the tool that Python 3.5 and 3.6 run, which npm/older_python.py makes."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

NPM = Path(__file__).parent.parent / "npm"
sys.path.insert(0, str(NPM))

import older_python_support as support  # noqa: E402

pytestmark = pytest.mark.skipif(
    sys.version_info < (3, 9), reason="the copy is made with Python 3.9 or later"
)


def run(text: str) -> dict[str, object]:
    names: dict[str, object] = {"__name__": __name__}
    # without the future imports of this file
    exec(compile(text, "<example>", "exec", dont_inherit=True), names)
    return names


def run_older(text: str) -> dict[str, object]:
    from older_python import older

    translated = older(text)
    for newer in ('f"', "f'", "annotations", "->", "import dataclass\n"):
        assert newer not in translated
    code = translated.replace("from riktigrefactor import older_python as _older", "")
    code = code.replace("from riktigrefactor.older_python", "from older_python_support")
    names: dict[str, object] = {"_older": support}
    exec(code, names)
    return names


F_STRINGS = """
from __future__ import annotations

number, text, width = 3.14159, "é{}", 8
results = [
    f"", f"{number}", f"{{{number}}}", f"{text!r:>{width}}|{number:.{2}f}", f"a{'b' f'{text}'}c",
    f"{ {'key': [1, 2]}['key'][0] }", f"%s {text!a}" "{plain}", f"{number:{'>'}{width}.1f}",
]
"""


def test_f_strings_give_the_same_text():
    assert run_older(F_STRINGS)["results"] == run(F_STRINGS)["results"]


def test_no_comma_after_the_last_starred_parameter():
    from older_python import older, support_module

    comma = re.compile(r"def [^:]*\*\w+,\s*\)")
    assert comma.search("def f(\n    a,\n    **b,\n): pass")
    assert not comma.search(older("def f(*a,): pass\ndef g(a, **b,): pass\n"))
    assert not comma.search(support_module())


def test_annotations_and_dictionaries():
    names = run_older(
        """
        from __future__ import annotations
        from collections import defaultdict
        def f(a: list[int], *b: int | None, c: str = "c") -> dict[str, int]:
            found: dict[str, int] = {"z": a, **{"y": b}, "x": c}
            unset: int
            return found
        result = f(1, 2)
        squares = {n: n * n for n in range(3)}
        groups = defaultdict(list)
        groups["one"].append(1)
        """.replace("\n        ", "\n")
    )

    assert list(names["result"].items()) == [("z", 1), ("y", (2,)), ("x", "c")]
    assert names["squares"] == {0: 0, 1: 1, 2: 4}
    assert names["groups"] == {"one": [1]}


DATACLASSES = """
from dataclasses import dataclass, field, replace
from typing import ClassVar

@dataclass(frozen=True, order=True)
class Point:
    x: int
    y: int = 0
    kind: ClassVar[str] = "point"

@dataclass(frozen=True)
class Named(Point):
    name: str = field(default="none", init=False)
    tags: list[str] = field(default_factory=list)

@dataclass
class Changing:
    value: int
    def __post_init__(self): self.twice = self.value * 2

@dataclass(eq=False)
class Same:
    value: int

def error_of(action):
    try:
        action()
    except Exception as error:
        return isinstance(error, AttributeError), type(error).__name__

changing = Changing(3)
changing.value = 4
results = [
    repr(Point(1)), repr(Named(1, tags=["a"])), Point(1) == Point(1, 0), Point(1) == Named(1), Point(1) < Point(1, 2),
    sorted([Point(2, 1), Point(1, 2)]) == [Point(1, 2), Point(2, 1)], hash(Point(1)) == hash(Point(1)),
    repr(replace(Point(1, 2), y=5)), repr(replace(Named(1, 2, ["b"]), x=5)), Named(1).tags is Named(1).tags,
    changing.twice, repr(changing), Changing.__hash__, Same(1) == Same(1), hash(Same(1)) is not None, Point.y, Point.kind,
    hasattr(Named, "tags"), error_of(lambda: setattr(Point(1), "x", 2)), error_of(lambda: delattr(Point(1), "x")),
    error_of(lambda: Point())[1], error_of(lambda: Point(1, 2, 3))[1], error_of(lambda: Named(1, name="n"))[1],
    error_of(lambda: Changing(1) < Changing(2))[1],
]
"""


def test_classes_behave_as_dataclasses_do():
    assert run_older(DATACLASSES)["results"] == run(DATACLASSES)["results"]


COMMAND = """
import subprocess, sys

def output_of(code, **options):
    done = subprocess.run(
        [sys.executable, "-c", "import sys; " + code], capture_output=True, text=True, encoding="utf-8", **options
    )
    return done.returncode, done.stdout, done.stderr

results = [
    output_of("print(ascii(sys.stdin.buffer.read()))", input="é"),
    output_of("sys.stderr.buffer.write(bytes([255])); sys.exit(3)", input="é", errors="replace"),
]
"""


def test_a_command_gives_the_same_output():
    assert run_older(COMMAND)["results"] == run(COMMAND)["results"]


def test_what_has_no_replacement_is_an_error():
    with pytest.raises(ValueError, match="asdict"):
        run_older("from dataclasses import asdict")
