"""The warning that pytest finds, or stops finding, what Rename or Remove Unused Import changes."""

import pytest

from riktigrefactor.protocol import Location, Position, RenameRequest, Success
from riktigrefactor.refactorings import REFACTORINGS_BY_NAME
from riktigrefactor.workspace import Workspace

NO_LONGER_A_TEST = "pytest will no longer find test_total by its name, as a test."


def messages(files, name, options, selected):
    path, text = next(iter(files.items()))
    line, column = next(
        (number, line.index(selected) + 1)
        for number, line in enumerate(text.splitlines(), 1)
        if selected in line
    )
    position = Position(line, column)
    refactoring = REFACTORINGS_BY_NAME[name]
    result = refactoring.run(
        refactoring.request_from_protocol(
            Location(path, position, position), {**options, "experimental": True}
        ),
        Workspace.from_texts("/project", files),
    )
    assert isinstance(result, Success), result
    return [
        warning.message
        for warning in result.warnings
        if warning.code == "framework-may-use"
    ]


def rename(text, old_name, new_name):
    return messages({"checks.py": text}, "rename", {"newName": new_name}, old_name)


@pytest.mark.parametrize(
    ("text", "old_name", "new_name", "expected"),
    [
        ("def test_total(): pass\n", "test_total", "total", [NO_LONGER_A_TEST]),
        (
            "def total(): pass\n",
            "total",
            "test_total",
            ["pytest will now find test_total by its name, as a test."],
        ),
        (
            "class TestOrder: pass\n",
            "TestOrder",
            "OrderChecks",
            ["pytest will no longer find TestOrder by its name, as a test class."],
        ),
        (
            "def pytest_configure(config): pass\n",
            "pytest_configure",
            "configure",
            [
                "pytest will no longer find pytest_configure by its name, as pytest_configure."
            ],
        ),
        (
            "def setup_module(): pass\n",
            "setup_module",
            "setup_function",
            [
                "pytest will no longer find setup_module by its name, as setup_module.",
                "pytest will now find setup_function by its name, as setup_function.",
            ],
        ),
        ("def test_total(): pass\n", "test_total", "test_sum", []),
        ("test_total = 1\n", "test_total", "total", []),
        ("def total(): pass\n", "total", "sum_of", []),
        (
            "import unittest\nclass TestOrder(unittest.TestCase): pass\n",
            "TestOrder",
            "OrderChecks",
            [],
        ),
    ],
)
def test_rename_says_what_pytest_finds_by_its_name(text, old_name, new_name, expected):
    assert rename(text, old_name, new_name) == expected


FIXTURE = """\
import pytest


@pytest.fixture
def db():
    return 5


def test_one(db):
    assert db == 5
"""


def test_renaming_a_fixture_reports_each_parameter_that_asks_for_it():
    assert rename(FIXTURE, "db()", "database") == [
        "db may be a pytest fixture, which tests ask for by its name; those parameters and strings are not renamed "
        "to database.",
        "This parameter may ask pytest for the fixture db, and is not renamed.",
    ]


def test_a_decorator_of_the_workspace_may_make_a_fixture_that_a_test_asks_for():
    text = FIXTURE.replace("@pytest.fixture", "@shared").replace(
        "import pytest", "from helpers import shared"
    )
    assert len(rename(text, "db()", "database")) == 2


def test_a_decorated_function_that_nothing_asks_for_is_no_fixture():
    text = "from web import route\n\n\n@route\ndef index():\n    return 1\n"
    assert rename(text, "index", "home") == []


@pytest.mark.parametrize(
    "text",
    [
        "def test_one(db):\n    assert db\n",
        "class TestOrder:\n    def test_one(self, db):\n        assert db\n",
        "import pytest\n\n\n@pytest.fixture\ndef one(db):\n    return db\n",
        "import pytest\n\n\n@pytest.mark.parametrize('db', [1])\ndef test_one(db):\n    assert db\n",
    ],
)
def test_renaming_a_parameter_that_pytest_passes_is_reported(text):
    [message] = messages({"checks.py": text}, "rename", {"newName": "base"}, "db)")
    assert message == (
        "pytest passes db by its name, as a fixture or an argument of parametrize, which is not renamed; it will look "
        "for base instead."
    )


def test_a_parameter_of_a_helper_is_not_reported():
    assert rename("def total(db):\n    return db\n", "db)", "base") == []


def test_removing_the_import_of_a_fixture_is_reported():
    files = {
        "conftest.py": "import fixtures\nfrom fixtures import price\n",
        "fixtures.py": "import pytest\n\n\n@pytest.fixture\ndef price():\n    return 2\n",
    }
    assert messages(files, "remove-unused-import", {}, "price") == [
        "pytest will no longer find price in conftest.py by its name, as a fixture."
    ]


@pytest.mark.parametrize(
    ("file", "settings"),
    [
        (
            "pytest.ini",
            "[pytest]\npython_classes = *Suite\npython_functions = check_*\n",
        ),
        (
            "setup.cfg",
            "[tool:pytest]\npython_functions =\n    check\npython_classes = *Suite\n",
        ),
        (
            "pyproject.toml",
            '[tool.pytest.ini_options]\npython_functions = ["check_*"]\npython_classes = ["*Suite"]\n',
        ),
    ],
)
def test_names_of_tests_in_the_configuration(tmp_path, file, settings):
    (tmp_path / file).write_text(settings)
    text = "def check_all(): pass\n\nclass OrderSuite:\n    def check_one(self): pass\n"
    (tmp_path / "checks.py").write_text(text)
    workspace = Workspace.load(tmp_path)
    run = REFACTORINGS_BY_NAME["rename"].run

    def warned(line, column, new_name):
        result = run(
            RenameRequest("checks.py", Position(line, column), new_name), workspace
        )
        return [w.message for w in result.warnings if w.code == "framework-may-use"]

    assert warned(1, 5, "verify_all") == [
        "pytest will no longer find check_all by its name, as a test."
    ]
    assert warned(1, 5, "check_everything") == []
    assert warned(3, 7, "OrderChecks") == [
        "pytest will no longer find OrderSuite by its name, as a test class."
    ]
    assert warned(4, 9, "verify_one") == [
        "pytest will no longer find OrderSuite.check_one by its name."
    ]
    assert warned(4, 9, "check_two") == []
