from __future__ import annotations

import sys
from pathlib import Path

import pytest
from inline_approval import verify_inline

from riktigrefactor.protocol import (
    Position,
    RefusalError,
    RequestMistakeError,
    TextEdit,
)
from riktigrefactor.workspace import CannotWriteError, Workspace, module_name_for_path


def make_workspace(tmp_path, files: dict[str, str | bytes]) -> Workspace:
    for relative, content in files.items():
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(
            content if isinstance(content, bytes) else content.encode("utf-8")
        )
    return Workspace.load(tmp_path)


def test_load_finds_python_files_and_skips_environments_and_hidden_directories(
    tmp_path,
):
    """
    app.py
    pkg/__init__.py
    pkg/mod.py
    """
    workspace = make_workspace(
        tmp_path,
        {
            "app.py": "x = 1\n",
            "pkg/__init__.py": "",
            "pkg/mod.py": "y = 2\n",
            ".git/hook.py": "bad syntax here(",
            ".hidden/thing.py": "bad syntax here(",
            "venv/pyvenv.cfg": "home = x",
            "venv/lib/site.py": "bad syntax here(",
            "pkg/__pycache__/mod.cpython-313.pyc.py": "bad syntax here(",
            "notes.txt": "not python",
        },
    )
    verify_inline("\n".join(sorted(workspace.files)))


def test_load_reads_a_file_in_build_or_hidden_directories_only_when_it_belongs_to_the_program(
    tmp_path,
):
    """
    .github/check.py
    app.py
    build/steps.py
    core.py
    tools/window.pyw
    """
    workspace = make_workspace(
        tmp_path,
        {
            "app.py": "import build.steps, core\n",
            "core.py": "x = 1\n",
            "tools/window.pyw": "y = 2\n",
            "build/steps.py": "print('imported by app.py')\n",
            "build/unrelated.py": "print('not imported')\n",
            "build/lib/core.py": "x = 1\n",
            "build/lib/app.py": "import core  # its own copy\n",
            ".github/check.py": "from core import x\n",
            ".hidden/standard.py": "import json\n",
            ".hidden/older_python.py": "import core\nprint core.x\n",
            ".ipynb_checkpoints/copy.py": "import core\n",
            "node_modules/tool/run.py": "import tool_helpers\n",
            "node_modules/tool/tool_helpers.py": "",
        },
    )
    verify_inline("\n".join(sorted(workspace.files)))


def test_load_reads_a_python_suffix_in_any_case_because_windows_imports_it(tmp_path):
    """
    app.py
    legacy.PY
    window.Pyw
    """
    workspace = make_workspace(
        tmp_path,
        {
            "app.py": "import legacy\n",
            "legacy.PY": "x = 1\n",
            "window.Pyw": "y = 2\n",
            "notes.pyi": "z: int\n",
        },
    )
    verify_inline("\n".join(sorted(workspace.files)))


@pytest.mark.parametrize(
    ("files", "module_name"),
    [
        ({"src/pkg/a.py": ""}, "pkg.a"),
        ({"src/pkg/a.py": "", "tests/test_a.py": "import pkg.a\n"}, "pkg.a"),
        (
            {
                "src/pkg/a.py": "",
                "src/__init__.py": "",
                "tests/test_a.py": "import pkg.a\n",
            },
            "pkg.a",
        ),
        ({"src/pkg/a.py": "", "src/__init__.py": ""}, "src.pkg.a"),
        ({"src/pkg/a.py": "", "main.py": "from src.pkg import a\n"}, "src.pkg.a"),
        ({"src/pkg/a.py": "from .. import b\n", "src/b.py": ""}, "src.pkg.a"),
    ],
)
def test_src_is_a_package_when_it_is_used_as_one(files, module_name):
    assert (
        Workspace.from_texts("/w", files).file("src/pkg/a.py").module_name
        == module_name
    )


def test_src_used_as_a_package_and_as_an_import_root_is_refused():
    with pytest.raises(RefusalError) as refusal:
        Workspace.from_texts(
            "/w",
            {"src/a.py": "", "main.py": "import src.a\n", "other.py": "import a\n"},
        )
    assert refusal.value.code == "ambiguous-module-name"


def test_module_names_support_packages_and_src_layout():
    """
    app.py -> ('app', False)
    pkg/__init__.py -> ('pkg', True)
    pkg/sub/mod.py -> ('pkg.sub.mod', False)
    src/pkg/mod.py -> ('pkg.mod', False)
    src/pkg/__init__.py -> ('pkg', True)
    my-dir/mod.py -> (None, False)
    __init__.py -> (None, True)
    """
    paths = [
        "app.py",
        "pkg/__init__.py",
        "pkg/sub/mod.py",
        "src/pkg/mod.py",
        "src/pkg/__init__.py",
        "my-dir/mod.py",
        "__init__.py",
    ]
    verify_inline(
        "\n".join(f"{path} -> {module_name_for_path(path)}" for path in paths)
    )


def test_file_that_does_not_parse_is_refused_with_its_location(tmp_path):
    with pytest.raises(RefusalError) as refusal:
        make_workspace(tmp_path, {"bad.py": "x = (\n"})
    assert refusal.value.code == "file-not-parseable"
    assert refusal.value.location.file == "bad.py"


def test_file_that_parses_but_does_not_compile_is_refused(tmp_path):
    with pytest.raises(RefusalError) as refusal:
        make_workspace(
            tmp_path,
            {"bad.py": "def f[T: (int, str) = int, *Ts, **P](a, b):\n    pass\n"},
        )
    assert refusal.value.code == "file-not-parseable"
    assert refusal.value.location.file == "bad.py"


def test_unsupported_encoding_is_refused(tmp_path):
    with pytest.raises(RefusalError) as refusal:
        make_workspace(
            tmp_path, {"latin.py": b"# -*- coding: latin-1 -*-\nx = '\xe9'\n"}
        )
    assert refusal.value.code == "unsupported-encoding"


def test_missing_workspace_and_missing_file(tmp_path):
    with pytest.raises(RequestMistakeError):
        Workspace.load(tmp_path / "nowhere")
    workspace = make_workspace(tmp_path, {"a.py": ""})
    with pytest.raises(RequestMistakeError):
        workspace.file("b.py")


def test_positions_count_unicode_scalar_values_not_utf16_units_or_bytes():
    workspace = Workspace.from_texts("/w", {"a.py": 'é = "😀" + x\nz = 1\n'})
    file = workspace.file("a.py")
    x_offset = file.text.index("x")
    assert x_offset == 10
    assert file.position_of_offset(x_offset) == Position(1, 11)
    assert file.offset_of_position(Position(1, 11)) == x_offset
    assert file.position_of_offset(file.text.index("z")) == Position(2, 1)


def test_ast_columns_are_utf8_bytes_and_are_converted_to_offsets():
    workspace = Workspace.from_texts("/w", {"a.py": 'é = "😀" + x\n'})
    file = workspace.file("a.py")
    name_x = file.tree.body[0].value.right
    assert name_x.col_offset == 14
    assert file.start_offset(name_x) == file.text.index("x")
    assert file.end_offset(name_x) == file.text.index("x") + 1


@pytest.mark.parametrize("line_break", ["\n", "\r\n", "\r"])
def test_line_breaks_of_every_kind_are_handled(line_break):
    text = f"a = 1{line_break}b = 'é'{line_break}c = b{line_break}"
    workspace = Workspace.from_texts("/w", {"a.py": text})
    file = workspace.file("a.py")
    name_c = file.tree.body[2].value
    assert file.start_offset(name_c) == text.rindex("b")
    assert file.position_of_offset(text.rindex("b")) == Position(3, 5)
    assert file.offset_of_position(Position(2, 6)) == text.index("é")


def test_form_feed_and_vertical_tab_do_not_end_lines():
    text = "a = 1\x0c\nb = 2\n"
    file = Workspace.from_texts("/w", {"a.py": text}).file("a.py")
    assert file.position_of_offset(text.index("b")) == Position(2, 1)


def test_position_past_the_end_of_a_line_or_file_is_a_mistake():
    file = Workspace.from_texts("/w", {"a.py": "ab\ncd\n"}).file("a.py")
    assert file.offset_of_position(Position(1, 3)) == 2
    for position in [Position(1, 4), Position(4, 1), Position(0, 1), Position(1, 0)]:
        with pytest.raises(RequestMistakeError):
            file.offset_of_position(position)


def test_apply_edits_replaces_text_and_keeps_everything_else_exactly():
    workspace = Workspace.from_texts(
        "/w", {"a.py": "x = 1  # keep\r\ny = x\r\n", "b.py": "z = 0\n"}
    )
    edits = [
        TextEdit("a.py", Position(2, 1), Position(2, 2), "why"),
        TextEdit("a.py", Position(1, 1), Position(1, 2), "ex"),
    ]
    assert workspace.apply_edits(edits) == {"a.py": "ex = 1  # keep\r\nwhy = x\r\n"}


def test_overlapping_edits_are_rejected():
    workspace = Workspace.from_texts("/w", {"a.py": "abcdef\n"})
    edits = [
        TextEdit("a.py", Position(1, 1), Position(1, 4), "X"),
        TextEdit("a.py", Position(1, 3), Position(1, 5), "Y"),
    ]
    with pytest.raises(RefusalError) as refusal:
        workspace.apply_edits(edits)
    assert refusal.value.code == "internal-verification-failed"


def test_adjacent_edits_and_insertions_are_allowed():
    workspace = Workspace.from_texts("/w", {"a.py": "abcdef\n"})
    edits = [
        TextEdit("a.py", Position(1, 1), Position(1, 3), "X"),
        TextEdit("a.py", Position(1, 3), Position(1, 3), "-"),
        TextEdit("a.py", Position(1, 3), Position(1, 5), "Y"),
    ]
    assert workspace.apply_edits(edits) == {"a.py": "X-Yef\n"}


def test_an_edit_at_the_start_of_a_file_that_does_not_exist_creates_it():
    workspace = Workspace.from_texts("/w", {"a.py": "x = 1\n"})
    edits = [TextEdit("pkg/b.py", Position(1, 1), Position(1, 1), "y = 2\n")]
    assert workspace.apply_edits(edits) == {"pkg/b.py": "y = 2\n"}


def test_an_edit_elsewhere_in_a_file_that_does_not_exist_is_an_error():
    workspace = Workspace.from_texts("/w", {"a.py": "x = 1\n"})
    with pytest.raises(RequestMistakeError):
        workspace.apply_edits(
            [TextEdit("b.py", Position(2, 1), Position(2, 1), "y = 2\n")]
        )


def test_write_texts_creates_a_new_file_and_its_directory(tmp_path):
    workspace = make_workspace(tmp_path, {"a.py": "x = 1\n"})
    workspace.write_texts({"pkg/b.py": "y = 2\n"})
    assert (tmp_path / "pkg" / "b.py").read_bytes() == b"y = 2\n"


def test_write_texts_keeps_byte_order_marks_and_line_endings(tmp_path):
    workspace = make_workspace(tmp_path, {"a.py": b"\xef\xbb\xbfx = 1\r\n"})
    assert workspace.file("a.py").text == "x = 1\r\n"
    workspace.write_texts({"a.py": "y = 1\r\n"})
    assert (tmp_path / "a.py").read_bytes() == b"\xef\xbb\xbfy = 1\r\n"


def test_with_texts_reparses_only_the_given_files():
    workspace = Workspace.from_texts("/w", {"a.py": "x = 1\n", "b.py": "y = 1\n"})
    changed = workspace.with_texts({"a.py": "x = 2\n"})
    assert changed.file("b.py") is workspace.file("b.py")
    assert changed.file("a.py").text == "x = 2\n"
    assert workspace.file("a.py").text == "x = 1\n"


def test_write_texts_restores_what_it_wrote_when_a_write_fails(tmp_path, monkeypatch):
    workspace = make_workspace(tmp_path, {"a.py": "x = 1\n", "b.py": "y = 2\n"})
    write_bytes = Path.write_bytes

    def fail_on_b(path, data):
        if path.name == "b.py":
            raise PermissionError("b.py is locked")
        return write_bytes(path, data)

    monkeypatch.setattr(Path, "write_bytes", fail_on_b)
    with pytest.raises(OSError, match="b.py is locked"):
        workspace.write_texts(
            {"a.py": "x = 10\n", "new/c.py": "z = 3\n", "b.py": "y = 20\n"}
        )
    assert (tmp_path / "a.py").read_bytes() == b"x = 1\n"
    assert not (tmp_path / "new").exists()


def test_load_reads_a_directory_reached_through_a_link_once(tmp_path):
    workspace = make_workspace(
        tmp_path, {"pkg/__init__.py": "", "pkg/mod.py": "def f():\n    return 1\n"}
    )
    try:
        if sys.platform == "win32":
            import _winapi

            _winapi.CreateJunction(str(tmp_path / "pkg"), str(tmp_path / "pkg_link"))
        else:
            (tmp_path / "pkg_link").symlink_to(
                tmp_path / "pkg", target_is_directory=True
            )
    except OSError as error:
        pytest.skip(f"cannot link a directory here: {error}")
    workspace = Workspace.load(tmp_path)
    assert sorted(workspace.files) == ["pkg/__init__.py", "pkg/mod.py"]
    assert workspace.files["pkg/mod.py"].paths_through_links == ("pkg_link/mod.py",)


def make_link(link, target):
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:
        pytest.skip("this system does not let the user make links")


@pytest.fixture
def root(tmp_path):
    (tmp_path / "root").mkdir()
    return tmp_path / "root"


def assert_writes_nothing(workspace, texts, message):
    before = {path: path.read_bytes() for path in files_below(workspace.root.parent)}
    with pytest.raises(CannotWriteError, match=message):
        workspace.write_texts(texts)
    after = {path: path.read_bytes() for path in files_below(workspace.root.parent)}
    assert after == before


def files_below(directory):
    return [path for path in directory.rglob("*") if path.is_file()]


def test_a_file_that_links_out_of_the_workspace_is_not_written(tmp_path, root):
    (tmp_path / "outside.py").write_bytes(b"x = 1\n")
    make_link(root / "a.py", tmp_path / "outside.py")
    workspace = make_workspace(root, {"b.py": "y = 1\n"})

    texts = {"b.py": "y = 2\n", "a.py": "x = 2\n"}
    assert_writes_nothing(workspace, texts, "a.py is a link")


def test_no_file_is_created_below_a_link_out_of_the_workspace(tmp_path, root):
    (tmp_path / "outside").mkdir()
    make_link(root / "lib", tmp_path / "outside")
    workspace = make_workspace(root, {"b.py": "y = 1\n"})

    assert_writes_nothing(workspace, {"lib/new.py": "x = 1\n"}, "lib/new.py is a link")
    assert list((tmp_path / "outside").iterdir()) == []


def test_a_link_inside_the_workspace_is_written_through(root):
    workspace = make_workspace(root, {"real/a.py": "x = 1\n"})
    make_link(root / "b.py", root / "real" / "a.py")
    workspace = Workspace.load(root)

    workspace.write_texts({"b.py": "x = 2\n"})

    assert (root / "real" / "a.py").read_bytes() == b"x = 2\n"


def test_a_workspace_reached_through_a_link_is_written(tmp_path, root):
    make_workspace(root, {"a.py": "x = 1\n"})
    make_link(tmp_path / "link", root)

    Workspace.load(tmp_path / "link").write_texts({"a.py": "x = 2\n"})

    assert (root / "a.py").read_bytes() == b"x = 2\n"


def test_a_file_that_changed_after_it_was_read_is_not_written(root):
    workspace = make_workspace(root, {"a.py": "x = 1\n", "b.py": "y = 1\n"})
    (root / "a.py").write_bytes(b"x = 1  # new\n")

    texts = {"b.py": "y = 2\n", "a.py": "x = 2\n"}
    assert_writes_nothing(workspace, texts, "a.py has changed")


def test_a_file_that_was_deleted_after_it_was_read_is_not_written(root):
    workspace = make_workspace(root, {"a.py": "x = 1\n", "b.py": "y = 1\n"})
    (root / "a.py").unlink()

    texts = {"b.py": "y = 2\n", "a.py": "x = 2\n"}
    assert_writes_nothing(workspace, texts, "a.py was deleted")


def test_a_file_to_create_that_exists_is_not_written(root):
    workspace = make_workspace(root, {"a.py": "x = 1\n"})
    (root / "b.py").write_bytes(b"y = 1\n")

    assert_writes_nothing(workspace, {"b.py": "y = 2\n"}, "b.py would be created")


def test_a_workspace_can_be_written_again_with_what_it_wrote(root):
    workspace = make_workspace(root, {"a.py": "x = 1\n"})
    workspace.write_texts({"a.py": "x = 2\n"})
    workspace.with_texts({"a.py": "x = 2\n"}).write_texts({"a.py": "x = 3\n"})
    assert (root / "a.py").read_bytes() == b"x = 3\n"
