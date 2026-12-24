"""What an import can mean when Python does not import from the root of the workspace."""

from __future__ import annotations

import pytest
from semantics_helpers import analyze_files

from riktigrefactor.semantics import Symbol, SymbolKind
from riktigrefactor.source_files import directories_given_to_pytest
from riktigrefactor.workspace import Workspace

DEFINITION = "def price(): return 1\n"


def files_that_price_may_be_from(files: dict[str, str]) -> set[str]:
    """The files whose `price` the name `price` of main.py, or of the only other importer, can be."""
    bindings = analyze_files(files)
    [importer] = [path for path, text in files.items() if "import price" in text]
    key = bindings.workspace.files[importer].module_key
    meaning = bindings.meanings.of_symbol(Symbol(SymbolKind.BINDING, key, (), "price"))
    return {
        bindings.modules[symbol.module].file.path
        for symbol in meaning.possible
        if symbol.module in bindings.modules
    }


@pytest.mark.parametrize(
    ("importer", "statement", "definition"),
    [
        ("app/report.py", "from prices import price", "app/prices.py"),
        ("tests/check.py", "from prices import price", "code/prices.py"),
        ("backend/tests/check.py", "from shop.prices import price", "backend/shop/prices.py"),
        ("my-app/tests/check.py", "from shop.prices import price", "my-app/shop/prices.py"),
        ("my-app/shop/report.py", "from .prices import price", "my-app/shop/prices.py"),
        ("my-app/shop/a/report.py", "from ..prices import price", "my-app/shop/prices.py"),
    ],
)  # fmt: skip
def test_an_import_reaches_the_file_below_any_import_root(
    importer, statement, definition
) -> None:
    found = files_that_price_may_be_from(
        {importer: f"{statement}\n", definition: DEFINITION}
    )

    assert found == {definition}


def test_an_import_that_works_from_the_root_means_only_that_file() -> None:
    found = files_that_price_may_be_from(
        {
            "main.py": "from prices import price\n",
            "prices.py": DEFINITION,
            "vendored/prices.py": DEFINITION,
        }
    )

    assert found == {"prices.py"}


def test_a_script_gets_the_file_next_to_it_first() -> None:
    found = files_that_price_may_be_from(
        {
            "app/main.py": "from prices import price\n",
            "prices.py": DEFINITION,
            "app/prices.py": DEFINITION,
        }
    )

    assert found == {"prices.py", "app/prices.py"}


def test_a_module_of_a_package_is_not_a_script_when_it_has_a_relative_import() -> None:
    found = files_that_price_may_be_from(
        {
            "app/main.py": "from . import other\nfrom prices import price\n",
            "app/other.py": "",
            "prices.py": DEFINITION,
            "app/prices.py": DEFINITION,
        }
    )

    assert found == {"prices.py"}


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("pyproject.toml", '[tool.pytest.ini_options]\npythonpath = [\n  "lib",\n  "."\n]\n'),
        ("pytest.ini", "[pytest]\npythonpath = lib .\n"),
        ("setup.cfg", "[tool:pytest]\npythonpath =\n    lib\n    .\n"),
    ],
)  # fmt: skip
def test_directories_that_pytest_puts_on_the_path(tmp_path, name, text) -> None:
    (tmp_path / name).write_text(text, encoding="utf-8")

    assert directories_given_to_pytest(tmp_path) == [(name, ()), (name, ("lib",))]


def test_pythonpath_of_pytest_puts_a_directory_before_the_root(tmp_path) -> None:
    (tmp_path / "pytest.ini").write_text("[pytest]\npythonpath = lib\n")
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "prices.py").write_text(DEFINITION)
    (tmp_path / "prices.py").write_text(DEFINITION)
    (tmp_path / "test_prices.py").write_text("from prices import price\n")
    from riktigrefactor.semantics import analyze_workspace

    bindings = analyze_workspace(Workspace.load(tmp_path))
    price = Symbol(SymbolKind.BINDING, "test_prices", (), "price")

    assert {s.module for s in bindings.meanings.of_symbol(price).possible} == {
        "prices",
        "lib.prices",
    }
