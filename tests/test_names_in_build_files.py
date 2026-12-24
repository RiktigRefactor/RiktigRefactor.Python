from __future__ import annotations

from pathlib import Path

import pytest

from riktigrefactor.names_in_build_files import (
    build_file_mentioning,
    build_files_in,
    words_that_entry_point_tables_may_hold,
)


def mentioning(root: Path, name: str, module: str) -> str | None:
    found = build_file_mentioning(build_files_in(root), name, module)
    return None if found is None else found.path


def test_an_entry_point_mentions_its_module_and_object(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project.scripts]\na = "pkg.cli:main"\n', encoding="utf-8"
    )

    assert mentioning(tmp_path, "main", "pkg.cli") == "pyproject.toml"
    assert mentioning(tmp_path, "other", "pkg.cli") is None
    assert mentioning(tmp_path, "main", "lib") is None


def test_build_files_in_subdirectories_are_read(tmp_path: Path) -> None:
    (tmp_path / "tool").mkdir()
    (tmp_path / "tool" / "pyproject.toml").write_text(
        '[project.scripts]\na = "tool.cli:main"\n', encoding="utf-8"
    )

    assert mentioning(tmp_path, "main", "tool.cli") == "tool/pyproject.toml"


def test_only_the_standard_tables_of_pyproject_are_read(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[project.entry-points.x]\na = "pkg.cli:main"\n[tool.poe.tasks]\nb = { script = "pkg.cli:other" }\n',
        encoding="utf-8",
    )

    assert mentioning(tmp_path, "main", "pkg.cli") == "pyproject.toml"
    assert mentioning(tmp_path, "other", "pkg.cli") is None


def test_configuration_of_other_tools_is_not_read(tmp_path: Path) -> None:
    (tmp_path / "setup.cfg").write_text(
        "[metadata]\nversion = attr: app.VERSION\n", encoding="utf-8"
    )
    (tmp_path / "tox.ini").write_text(
        '[testenv]\ncommands = python -c "import app; app.VERSION"\n', encoding="utf-8"
    )
    (tmp_path / "pytest.ini").write_text(
        "[pytest]\nfilterwarnings = error::app.VERSION\n", encoding="utf-8"
    )

    assert mentioning(tmp_path, "VERSION", "app") is None


def test_the_entry_points_of_setuptools_in_setup_cfg_are_read(tmp_path: Path) -> None:
    (tmp_path / "setup.cfg").write_text(
        "[metadata]\nname = pkg\ndescription = 100% other\n\n[options.entry_points]\nconsole_scripts =\n"
        "    script = pkg.cli:main\n    second = pkg.cli:Tool.run [extra]\npkg.plugins = one = pkg.one:make\n",
        encoding="utf-8",
    )

    for name in ("main", "Tool", "make"):
        assert mentioning(tmp_path, name, "pkg.cli") == "setup.cfg"
    for name in ("script", "second", "other", "name", "console_scripts"):
        assert mentioning(tmp_path, name, "pkg.cli") is None


def test_the_script_and_plugin_tables_of_poetry_are_read(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.poetry]\nname = "pkg"\ndescription = "other"\n[tool.poetry.scripts]\na = "pkg.cli:main"\n'
        'b = { reference = "pkg.cli:second", type = "console" }\n'
        '[tool.poetry.plugins."pkg.plugins"]\nc = "pkg.one:make"\n',
        encoding="utf-8",
    )

    for name in ("main", "second", "make"):
        assert mentioning(tmp_path, name, "pkg.cli") == "pyproject.toml"
    assert mentioning(tmp_path, "other", "pkg.cli") is None


def test_a_build_file_that_cannot_be_read_stops_the_tool(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "entry_points.txt").write_text("[console_scripts]\n", encoding="utf-8")
    original = Path.read_text

    def unreadable(path: Path, *args: object, **kwargs: object) -> str:
        if path.name == "entry_points.txt":
            raise PermissionError(13, "Permission denied", str(path))
        return original(path, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "read_text", unreadable)

    with pytest.raises(PermissionError):
        build_files_in(tmp_path)


def test_files_that_tools_resolve_names_from_are_read(tmp_path: Path) -> None:
    (tmp_path / "demo.egg-info").mkdir()
    (tmp_path / "demo.egg-info" / "entry_points.txt").write_text(
        "[console_scripts]\na = pkg.cli:main\n", encoding="utf-8"
    )

    assert mentioning(tmp_path, "main", "pkg.cli") == "demo.egg-info/entry_points.txt"


def test_configuration_files_are_read_unless_they_cannot_configure_logging(
    tmp_path: Path,
) -> None:
    (tmp_path / "logging.ini").write_text(
        "[handlers]\nkeys=h\n[handler_h]\nclass=app.Handler\n", encoding="utf-8"
    )
    (tmp_path / "logging.yaml").write_text(
        "version: 1\nhandlers:\n  h:\n    (): app.make\n", encoding="utf-8"
    )
    (tmp_path / "app.ini").write_text("[app]\nentry = data:load\n", encoding="utf-8")
    (tmp_path / "app.json").write_text(
        '{"module": "data", "function": "save"}', encoding="utf-8"
    )

    assert mentioning(tmp_path, "Handler", "app") == "logging.ini"
    assert mentioning(tmp_path, "make", "app") == "logging.yaml"
    assert mentioning(tmp_path, "load", "data") is None
    assert mentioning(tmp_path, "save", "data") is None


def test_developer_scripts_are_not_read(tmp_path: Path) -> None:
    for name in ("Makefile", "run.sh", "run.ps1", "run.bat", "Dockerfile"):
        (tmp_path / name).write_text(
            'python -c "import tool; tool.go()"\n', encoding="utf-8"
        )

    assert mentioning(tmp_path, "go", "tool") is None


@pytest.mark.parametrize(
    ("text", "holds_main"),
    [
        ('[project.scripts]\na = "pkg.cli:main"', True),
        ('[project]\nscripts.a = "pkg.cli:main"', True),
        ('[project]\nscripts = { a = "pkg.cli:main" }', True),
        ('project.scripts.a = "pkg.cli:main"', True),
        ('[project]\n"scripts".a = "pkg.cli:main"', True),
        ('["project"."scripts"]\na = "pkg.cli:main"', True),
        ('[tool.poe]\nb = 1\n[ project . scripts ]\na = "pkg.cli:main"', True),
        ('[tool.poe]\nb = 1\n["project".scripts]\na = "pkg.cli:main"', True),
        ("[project.scripts]\na = 'pkg.cli:\\u006dain'", True),
        (
            '[project]\ndescription = """\n[tool.poe]\n"""\nscripts.a = "pkg.cli:main"',
            True,
        ),
        ('[tool.poe.tasks]\nb = { script = "pkg.cli:main" }', False),
        ('[project]\nname = "main"', False),
        ('[tool.poetry.scripts]\na = "pkg.cli:main"', True),
        ('[tool."poetry".plugins."flask.commands"]\na = "pkg.cli:main"', True),
        ('[tool.poetry]\nscripts = { a = "pkg.cli:main" }', True),
        ('[tool.poetry]\nscripts.a = "pkg.cli:main"', True),
        ('[tool.poetry]\nname = "main"', False),
        ('[tool.poetry.dependencies]\nmain = "1"', False),
    ],
)
def test_without_a_toml_parser_all_that_may_be_an_entry_point_counts(
    text: str, *, holds_main: bool
) -> None:
    assert ("main" in words_that_entry_point_tables_may_hold(text)) == holds_main
