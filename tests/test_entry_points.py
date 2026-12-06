from pathlib import Path

from riktigrefactor.entry_points import entry_points_in


def texts(root: Path) -> list[str]:
    return sorted(entry.text for entry in entry_points_in(root))


def test_poetry_scripts_and_plugins_are_entry_points(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.poetry.scripts]\na = "pkg.cli:main"\nb = { callable = "pkg.gui:App.run" }\n'
        '[tool.poetry.plugins."x.group"]\nc = "pkg.plugin"\n',
        encoding="utf-8",
    )

    assert texts(tmp_path) == ["pkg.cli:main", "pkg.gui:App.run", "pkg.plugin", "x.group"]


def test_extras_are_not_part_of_the_path(tmp_path: Path) -> None:
    (tmp_path / "setup.cfg").write_text("[options.entry_points]\nx.group =\n    a = pkg.cli:main [fast, small]\n", encoding="utf-8")

    assert texts(tmp_path) == ["pkg.cli:main"]


def test_entry_points_of_setup_py_written_as_text_are_read(tmp_path: Path) -> None:
    (tmp_path / "setup.py").write_text('setup(entry_points="""\n[console_scripts]\na = pkg.cli:main\n""")\n', encoding="utf-8")

    assert texts(tmp_path) == ["pkg.cli:main"]


def test_build_files_that_do_not_parse_declare_nothing(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("[project\n", encoding="utf-8")
    (tmp_path / "setup.py").write_text("setup(entry_points=ENTRY_POINTS)\n", encoding="utf-8")

    assert texts(tmp_path) == []


def test_every_string_of_pyproject_is_read(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        '[tool.flit.scripts]\na = "pkg.cli:run"\n[tool.pdm.scripts]\nb = {call = "pkg.cli:App.run"}\n'
        '[tool.poe.tasks]\nc = {script = "pkg.tasks:build(fast=True)"}\n',
        encoding="utf-8",
    )

    assert texts(tmp_path) == ["pkg.cli:App.run", "pkg.cli:run", "pkg.tasks:build"]


def test_a_dotted_path_names_a_global_after_any_start_that_is_a_module(tmp_path: Path) -> None:
    (tmp_path / "tox.ini").write_text("[testenv]\ncommands = python -c 'import pkg.cli; pkg.cli.run()'\n", encoding="utf-8")

    [entry] = [e for e in entry_points_in(tmp_path) if e.text == "pkg.cli.run"]

    assert entry.names_a_global("pkg.cli", "run")
    assert entry.names_a_global("pkg", "cli")
    assert not entry.names_a_global("pkg.cli", "other")


def test_entry_points_of_the_options_of_setup_cfg_and_the_files_it_reads_are_read(tmp_path: Path) -> None:
    (tmp_path / "setup.cfg").write_text(
        "[options]\nentry_points =\n    [console_scripts]\n    a = pkg.cli:run\n[metadata]\nlong_description = file: more.cfg\n",
        encoding="utf-8",
    )
    (tmp_path / "more.cfg").write_text("[console_scripts]\nb = pkg.gui:main\n", encoding="utf-8")

    assert {"pkg.cli:run", "pkg.gui:main"} <= set(texts(tmp_path))


def test_build_files_in_subdirectories_are_read(tmp_path: Path) -> None:
    (tmp_path / "tool").mkdir()
    (tmp_path / "tool" / "pyproject.toml").write_text('[project.scripts]\na = "tool.cli:main"\n', encoding="utf-8")

    assert texts(tmp_path) == ["tool.cli:main"]
