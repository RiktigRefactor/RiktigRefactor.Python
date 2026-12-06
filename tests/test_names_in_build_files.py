from pathlib import Path

from riktigrefactor.names_in_build_files import build_file_mentioning, build_files_in


def mentioning(root: Path, name: str, module: str) -> str | None:
    found = build_file_mentioning(build_files_in(root), name, module)
    return None if found is None else found.path


def test_an_entry_point_mentions_its_module_and_object(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project.scripts]\na = "pkg.cli:main"\n', encoding="utf-8")

    assert mentioning(tmp_path, "main", "pkg.cli") == "pyproject.toml"
    assert mentioning(tmp_path, "other", "pkg.cli") is None
    assert mentioning(tmp_path, "main", "lib") is None


def test_any_syntax_counts_as_words(tmp_path: Path) -> None:
    (tmp_path / "setup.cfg").write_text("[metadata]\nversion = attr: app.VERSION\n", encoding="utf-8")
    (tmp_path / "tox.ini").write_text("[testenv]\ncommands = python -c \"import tool; tool.go()\"\n", encoding="utf-8")
    (tmp_path / "setup.py").write_text('setup(entry_points={"x": ["a = " + "pkg" + ".cli:" + "run"]})\n', encoding="utf-8")

    assert mentioning(tmp_path, "VERSION", "app") == "setup.cfg"
    assert mentioning(tmp_path, "go", "tool") == "tox.ini"
    assert mentioning(tmp_path, "run", "pkg.cli") == "setup.py"


def test_files_that_do_not_parse_are_read(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project\na = "pkg.cli:main"\n', encoding="utf-8")

    assert mentioning(tmp_path, "main", "pkg.cli") == "pyproject.toml"


def test_files_named_after_file_are_read(tmp_path: Path) -> None:
    (tmp_path / "setup.cfg").write_text("[options]\nentry_points = file: more.cfg\n", encoding="utf-8")
    (tmp_path / "more.cfg").write_text("[console_scripts]\nb = pkg.gui:main\n", encoding="utf-8")

    assert mentioning(tmp_path, "main", "pkg.gui") == "more.cfg"


def test_build_files_in_subdirectories_are_read(tmp_path: Path) -> None:
    (tmp_path / "tool").mkdir()
    (tmp_path / "tool" / "pyproject.toml").write_text('[project.scripts]\na = "tool.cli:main"\n', encoding="utf-8")

    assert mentioning(tmp_path, "main", "tool.cli") == "tool/pyproject.toml"
