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

    assert texts(tmp_path) == ["pkg.cli:main", "pkg.gui:App.run", "pkg.plugin"]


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


def test_build_files_in_subdirectories_are_read(tmp_path: Path) -> None:
    (tmp_path / "tool").mkdir()
    (tmp_path / "tool" / "pyproject.toml").write_text('[project.scripts]\na = "tool.cli:main"\n', encoding="utf-8")

    assert texts(tmp_path) == ["tool.cli:main"]
