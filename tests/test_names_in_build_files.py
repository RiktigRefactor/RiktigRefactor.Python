from pathlib import Path

import pytest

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


def test_a_build_file_that_cannot_be_read_stops_the_tool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "setup.cfg").write_text("[metadata]\nversion = attr: app.VERSION\n", encoding="utf-8")
    original = Path.read_text

    def unreadable(path: Path, *args: object, **kwargs: object) -> str:
        if path.name == "setup.cfg":
            raise PermissionError(13, "Permission denied", str(path))
        return original(path, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "read_text", unreadable)

    with pytest.raises(PermissionError):
        build_files_in(tmp_path)


def test_a_file_that_file_names_and_is_missing_is_skipped(tmp_path: Path) -> None:
    (tmp_path / "setup.cfg").write_text("[metadata]\nlong_description = file: missing.md\n", encoding="utf-8")

    assert [file.path for file in build_files_in(tmp_path)] == ["setup.cfg"]


def test_files_that_tools_resolve_names_from_are_read(tmp_path: Path) -> None:
    (tmp_path / "demo.egg-info").mkdir()
    (tmp_path / "demo.egg-info" / "entry_points.txt").write_text("[console_scripts]\na = pkg.cli:main\n", encoding="utf-8")
    (tmp_path / "pytest.ini").write_text("[pytest]\nfilterwarnings = error::app.Noisy\n", encoding="utf-8")

    assert mentioning(tmp_path, "main", "pkg.cli") == "demo.egg-info/entry_points.txt"
    assert mentioning(tmp_path, "Noisy", "app") == "pytest.ini"


def test_configuration_files_are_read_unless_they_cannot_configure_logging(tmp_path: Path) -> None:
    (tmp_path / "logging.ini").write_text("[handlers]\nkeys=h\n[handler_h]\nclass=app.Handler\n", encoding="utf-8")
    (tmp_path / "logging.yaml").write_text("version: 1\nhandlers:\n  h:\n    (): app.make\n", encoding="utf-8")
    (tmp_path / "app.ini").write_text("[app]\nentry = data:load\n", encoding="utf-8")
    (tmp_path / "app.json").write_text('{"module": "data", "function": "save"}', encoding="utf-8")

    assert mentioning(tmp_path, "Handler", "app") == "logging.ini"
    assert mentioning(tmp_path, "make", "app") == "logging.yaml"
    assert mentioning(tmp_path, "load", "data") is None
    assert mentioning(tmp_path, "save", "data") is None


def test_developer_scripts_are_not_read(tmp_path: Path) -> None:
    for name in ("Makefile", "run.sh", "run.ps1", "run.bat", "Dockerfile"):
        (tmp_path / name).write_text('python -c "import tool; tool.go()"\n', encoding="utf-8")

    assert mentioning(tmp_path, "go", "tool") is None
