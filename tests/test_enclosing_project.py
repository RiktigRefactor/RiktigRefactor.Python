from __future__ import annotations

import json
import os
import warnings
from pathlib import Path

import pytest

from riktigrefactor.cli import main
from riktigrefactor.mcp_tools import call_tool
from riktigrefactor.protocol import RequestMistakeError
from riktigrefactor.workspace import Workspace


@pytest.fixture
def directory(tmp_path):
    return tmp_path.resolve()


def write_files(directory: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        file = directory / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")


def assert_is_only_a_part(directory: Path, opened: str, to_open: str, why: str) -> None:
    with pytest.raises(RequestMistakeError) as mistake:
        Workspace.load(directory / opened)

    why = why.replace("DIRECTORY", str(directory))
    assert str(mistake.value) == (
        f"The workspace {directory / opened} is only a part of a project: {why}. "
        f"Use {directory / to_open} as the workspace."
    )


def assert_can_be_opened(directory: Path, opened: str) -> None:
    assert Workspace.load(directory / opened).files


REPOSITORY = {".git/HEAD": ""}
PROJECT = {"pyproject.toml": ""}


@pytest.mark.parametrize("use", ["use.py", "src/use.py", "tests/test_pkg.py"])
def test_a_package_used_by_code_around_it_is_only_a_part(directory, use):
    write_files(
        directory,
        {
            "src/pkg/__init__.py": "",
            "src/pkg/a.py": "def f(): pass\n",
            use: "from pkg.a import f\n",
        },
    )

    assert_is_only_a_part(
        directory,
        opened="src/pkg",
        to_open="src" if use == "src/use.py" else ".",
        why=f"{Path('DIRECTORY', use)} imports pkg from it",
    )


def test_a_package_that_imports_itself_by_name_is_only_a_part(directory):
    write_files(
        directory,
        {"pkg/__init__.py": "", "pkg/a.py": "", "pkg/b.py": "import pkg.a\n"},
    )

    assert_is_only_a_part(
        directory,
        opened="pkg",
        to_open=".",
        why=f"{Path('DIRECTORY', 'pkg/b.py')} imports pkg from it",
    )


def test_a_package_of_a_project_or_repository_is_only_a_part(directory):
    package = {"pkg/__init__.py": "", "pkg/inner/__init__.py": ""}
    write_files(directory / "repository", {**REPOSITORY, **package})
    write_files(directory / "project", {**PROJECT, **package})
    write_files(directory / "neither", package)

    for project in ("repository", "project", "neither"):
        assert_is_only_a_part(
            directory,
            opened=f"{project}/pkg/inner",
            to_open=project,
            why="it is a package, inner",
        )
    assert_is_only_a_part(
        directory,
        opened="project/pkg",
        to_open="project",
        why="it is a package, pkg",
    )


@pytest.mark.parametrize("opened", ["src", "src/namespace", "src/namespace/pkg"])
def test_a_source_directory_of_a_project_is_only_a_part(directory, opened):
    write_files(directory, {**PROJECT, "src/namespace/pkg/a.py": ""})

    assert_is_only_a_part(
        directory,
        opened,
        to_open=".",
        why="it is source code of the project in DIRECTORY",
    )


def test_a_project_that_another_one_of_the_repository_imports_is_only_a_part(directory):
    write_files(
        directory,
        {
            **REPOSITORY,
            "core/pyproject.toml": "",
            "core/src/core/__init__.py": "",
            "core/src/core/a.py": "",
            "app/pyproject.toml": "",
            "app/main.py": "from core.a import f\n",
        },
    )

    assert_is_only_a_part(
        directory,
        opened="core",
        to_open=".",
        why=f"{Path('DIRECTORY', 'app/main.py')} imports core from it",
    )
    assert_is_only_a_part(
        directory,
        opened="core/src/core",
        to_open=".",
        why="it is a package, core",
    )
    assert_can_be_opened(directory, "app")


@pytest.mark.parametrize(
    "use",
    [
        "from .part import a\n",
        "from .part.a import f\n",
        "import pkg.part.a\n",
        "from pkg.part import a\n",
        "import importlib\nimportlib.import_module('pkg.part.a')\n",
    ],
)
def test_a_directory_without_an_initializer_used_by_code_around_it_is_only_a_part(
    directory, use
):
    write_files(
        directory, {**REPOSITORY, "pkg/part/a.py": "def f(): pass\n", "pkg/use.py": use}
    )

    with pytest.raises(RequestMistakeError, match="use.py imports pkg.part"):
        Workspace.load(directory / "pkg" / "part")


def test_a_directory_that_nothing_around_it_uses_can_be_opened(directory):
    write_files(
        directory,
        {
            **REPOSITORY,
            **PROJECT,
            "pkg/__init__.py": "",
            "pkg/util.py": "",
            "pkg/use.py": "import json, pkg.util, os.path\nfrom . import util\n",
            "scripts/run.py": "import util, pkg.util\n",
            "scripts/util.py": "",
            "scripts/json.py": "",
            "tests/test_pkg.py": "import pkg.util\n",
        },
    )

    assert_can_be_opened(directory, "scripts")
    assert_can_be_opened(directory, "tests")


def test_a_module_of_the_same_name_nearer_to_the_import_is_the_one_it_means(directory):
    write_files(
        directory,
        {
            **REPOSITORY,
            "first/app.py": "",
            "second/app.py": "",
            "second/main.py": "import app\n",
            "second/tests/test_app.py": "import app\n",
            "third/src/app.py": "",
            "third/tests/test_app.py": "import app\n",
        },
    )

    assert_can_be_opened(directory, "first")
    assert_is_only_a_part(
        directory,
        opened="third/src",
        to_open="third",
        why=f"{Path('DIRECTORY', 'third/tests/test_app.py')} imports app from it",
    )


@pytest.mark.parametrize(
    "files",
    [
        {"main.py": "import util\n", "util.py": ""},
        {"namespace/pkg/a.py": "", "use.py": "import namespace.pkg.a\n"},
        {**PROJECT, "src/pkg/__init__.py": "", "tests/test_pkg.py": "import pkg\n"},
        {**REPOSITORY, "pkg/__init__.py": "", "use.py": "import pkg\n"},
        {**REPOSITORY, "__init__.py": "", "a.py": "from . import b\n", "b.py": ""},
        {**PROJECT, "__init__.py": "", "a.py": ""},
        {"__init__.py": "", "main.py": "import util\n", "util.py": ""},
        {"only.py": ""},
    ],
    ids=[
        "scripts",
        "namespace package",
        "src layout",
        "flat layout",
        "repository that is a package",
        "project that is a package",
        "scripts with an initializer",
        "one file",
    ],
)
def test_a_project_can_be_opened_at_its_root(directory, files):
    write_files(directory / "root", files)

    assert_can_be_opened(directory, "root")


def test_scripts_with_an_initializer_that_nothing_around_them_uses_can_be_opened(
    directory,
):
    scripts = {"__init__.py": "", "main.py": "import util\n", "util.py": ""}
    write_files(directory / "repository", REPOSITORY)
    write_files(directory / "repository/scripts", scripts)
    assert_can_be_opened(directory, "repository/scripts")

    write_files(directory / "repository", {"use.py": "import scripts.util\n"})
    assert_is_only_a_part(
        directory,
        opened="repository/scripts",
        to_open="repository",
        why=f"{Path('DIRECTORY', 'repository/use.py')} imports scripts from it",
    )


def test_code_around_the_workspace_gives_no_syntax_warning(directory):
    write_files(
        directory,
        {**REPOSITORY, "scripts/a.py": "", "use.py": "a = '\\d'\nimport b\n"},
    )

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert_can_be_opened(directory, "scripts")


@pytest.mark.skipif(
    not hasattr(os, "geteuid") or os.geteuid() == 0,
    reason="only a user other than root may not read a directory without permissions",
)
def test_a_directory_around_the_workspace_that_may_not_be_read_is_not_looked_at(
    directory,
):
    write_files(directory, {**REPOSITORY, "scripts/a.py": "", "private/use.py": ""})
    private = directory / "private"
    private.chmod(0)
    try:
        assert_can_be_opened(directory, "scripts")
    finally:
        private.chmod(0o700)


def test_other_repositories_and_code_that_does_not_belong_to_the_project_are_not_looked_at(
    directory,
):
    use = "import scripts.a\n"
    write_files(
        directory,
        {
            **PROJECT,
            "use.py": use,
            "repository/.git/HEAD": "",
            "repository/scripts/a.py": "",
            "repository/other/.git/HEAD": "",
            "repository/other/use.py": use,
            "repository/venv/pyvenv.cfg": "",
            "repository/venv/use.py": use,
            "repository/build/use.py": use,
            "repository/.hidden/use.py": use,
            "repository/python_2.py": "import scripts.a\nprint scripts.a\n",
            "repository/latin_1.py": use,
        },
    )
    (directory / "repository/latin_1.py").write_bytes(b"import scripts.a # \xe9\n")

    assert_can_be_opened(directory, "repository/scripts")


def test_the_command_line_and_the_mcp_server_report_the_mistake(directory, capsys):
    write_files(
        directory, {**PROJECT, "pkg/__init__.py": "", "pkg/a.py": "def f(): pass\n"}
    )
    workspace = str(directory / "pkg")
    message = (
        f"The workspace {workspace} is only a part of a project: it is a package, pkg. "
        f"Use {directory} as the workspace."
    )
    arguments = ["--workspace", workspace, "--file", "a.py", "--at", "1:5"]

    exit_code = main(["rename", *arguments, "--new-name", "g"])

    assert exit_code == 2
    assert message in capsys.readouterr().err
    assert call_tool(
        "rename",
        {
            "workspace": workspace,
            "location": {"file": "a.py", "selectionPattern": "def (f)"},
            "options": {"newName": "g"},
        },
    ) == {"content": [{"type": "text", "text": message}], "isError": True}


def test_doctor_reports_that_the_workspace_does_not_load(directory, capsys):
    write_files(directory, {**PROJECT, "src/a.py": ""})

    main(["doctor", "--json", "--workspace", str(directory / "src")])

    report = json.loads(capsys.readouterr().out)
    assert report["workspace"]["status"] == "failed"
    assert "only a part of a project" in report["workspace"]["message"]
