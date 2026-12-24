"""Tests of Extract Constant that the case format cannot express: multi-line selections and the command line."""

from riktigrefactor import cli
from riktigrefactor.extract_constant import extract_constant
from riktigrefactor.protocol import ExtractConstantRequest, Location, Position
from riktigrefactor.workspace import Workspace

TENNIS = """\
def running_score(points):
    _result = ""
    _result += {
        0: "Love",
        1: "Fifteen",
    }[points]
    return _result
"""


def extract(text, start, end, name, also=()):
    workspace = Workspace.from_texts("root", {"main.py": text})
    request = ExtractConstantRequest(
        "main.py",
        start,
        end,
        name,
        tuple(Location("main.py", *span) for span in also),
        experimental=True,
    )
    result = extract_constant(request, workspace)
    if result.status != "success":
        return result.reasons[0].code
    return workspace.apply_edits(result.edits)["main.py"]


def test_a_multi_line_display_is_dedented_to_the_line_it_starts_on():
    assert extract(TENNIS, Position(3, 16), Position(6, 6), "POINT_NAMES") == (
        "POINT_NAMES = {\n"
        '    0: "Love",\n'
        '    1: "Fifteen",\n'
        "}\n"
        "\n"
        "\n"
        "def running_score(points):\n"
        '    _result = ""\n'
        "    _result += POINT_NAMES[points]\n"
        "    return _result\n"
    )


def test_implicitly_joined_strings_on_several_lines_are_parenthesized():
    text = 'def f():\n    return print("a"\n                 "b")\n'
    assert extract(text, Position(2, 18), Position(3, 21), "AB") == (
        'AB = ("a"\n             "b")\n\n\ndef f():\n    return print(AB)\n'
    )


def test_a_method_of_a_string_literal_is_kept():
    text = 'def f(names):\n    return ", ".join(names)\n'
    assert extract(text, Position(2, 12), Position(2, 16), "SEPARATOR") == (
        'SEPARATOR = ", "\n\n\ndef f(names):\n    return SEPARATOR.join(names)\n'
    )


def test_the_same_additional_occurrence_twice_is_refused():
    text = "def f():\n    return 7\n"
    span = (Position(2, 12), Position(2, 13))
    assert extract(text, *span, "SEVEN", also=[span]) == "invalid-selection"


def test_an_import_that_shares_its_line_is_refused():
    text = "import sys; print(sys)\n\n\ndef f():\n    return 7\n"
    assert extract(text, Position(5, 12), Position(5, 13), "SEVEN") == "not-implemented"


def test_a_name_that_getattr_looks_up_is_refused():
    text = 'import sys\n\n\ndef f():\n    return 7\n\n\nassert not hasattr(sys.modules[__name__], "SEVEN")\n'
    assert (
        extract(text, Position(5, 12), Position(5, 13), "SEVEN")
        == "dynamic-access-possible"
    )


def test_the_command_applies_with_additional_occurrences(tmp_path, capsys):
    (tmp_path / "main.py").write_text(
        "def f():\n    return 7\n\n\ndef g():\n    return 7\n", encoding="utf-8"
    )
    exit_code = cli.main(
        [
            "extract-constant",
            "--experimental",
            "--workspace",
            str(tmp_path),
            "--file",
            "main.py",
            "--range",
            "2:12-2:13",
            "--selection-pattern",
            "7",
            "--new-name",
            "SEVEN",
            "--also",
            "6:12-6:13",
            "--apply",
        ]
    )
    assert exit_code == 0
    assert (tmp_path / "main.py").read_text(encoding="utf-8") == (
        "SEVEN = 7\n\n\ndef f():\n    return SEVEN\n\n\ndef g():\n    return SEVEN\n"
    )


def test_a_comment_in_an_occurrence_after_a_carriage_return_alone_is_dropped():
    text = (
        'def a(key):\r    return {1: "x", 2: "y"}[key]\r'
        'def b(key):\n    return {\n        1: "x",  # one\n        2: "y",\n    }[key]\n'
    )
    also = [(Position(4, 12), Position(7, 6))]
    span = (Position(2, 12), Position(2, 28))
    assert extract(text, *span, "LETTERS", also).endswith(
        "def a(key):\r    return LETTERS[key]\rdef b(key):\n    return LETTERS[key]\n"
    )
