"""riktig-py starts itself with the version of Python that a project is checked against."""

import json
import os
import shutil
import subprocess
import sys

import pytest

from riktigrefactor import cli, mcp_tools, other_python
from riktigrefactor.protocol import RefusalError
from riktigrefactor.python_version import RUNNING_VERSION, ChosenVersion, name_of

pytestmark = pytest.mark.projects_name_their_python

VERSIONS = [(3, minor) for minor in range(5, 16)]


def python_for(version):
    """Skips the test without that Python, except on CI, which installs Python 3.8 for these tests."""
    try:
        return other_python.find_python(ChosenVersion(version, "the test"))
    except RefusalError:
        if version == (3, 8) and os.environ.get("RIKTIG_TESTS_NEED_PYTHON_3_8"):
            raise
        return pytest.skip(f"needs Python {name_of(version)}")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    return root


def write_program(project, text, version):
    (project / "app.py").write_text(text, encoding="utf-8")
    save_version(project, version)


def save_version(project, version):
    setting = f'python = "{name_of(version)}"\n'
    (project / "riktig.toml").write_text(setting, encoding="utf-8")


def outcome_of(python, program):
    done = subprocess.run(
        [python.executable, str(program)],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return done.returncode, done.stdout


# --------------------------------------------------------------------------------------------------------------------
# Code that newer versions of Python read otherwise than Python 3.8 (issue 18)
# --------------------------------------------------------------------------------------------------------------------

STARRED_TUPLE_IN_FOR = """\
def framed(words):
    return "<", *words, ">"


def show(words):
    for word in framed(words):
        print(word)


show(["a", "b"])
"""

LAMBDA_CALL_AS_DECORATOR = """\
def loud(function):
    return lambda: function().upper()


def greeting(name):
    @loud
    def text():
        return "hello " + name

    return text()


print(greeting("ann"))
"""

ANNOTATIONS_WITH_SIDE_EFFECTS = """\
registered = []


def register(kind):
    registered.append(kind.__name__)
    return kind


def half(number: register(int)) -> register(float):
    return number / 2


def main():
    return half(5)


print(main(), registered)
"""

# Python 3.8 stops with a NameError at the annotation, and must go on doing so.
CALLED_BY_AN_ANNOTATION_TOO_EARLY = """\
def price():
    return base()


def order(cost: price()):
    pass


def base():
    return 3


print(price())
"""


@pytest.mark.parametrize(
    ("program", "command"),
    [
        (STARRED_TUPLE_IN_FOR, ["inline-function", "--at", "6:17"]),
        (LAMBDA_CALL_AS_DECORATOR, ["extract-iife", "--range", "6:6-6:10"]),
        (
            ANNOTATIONS_WITH_SIDE_EFFECTS,
            ["inline-function", "--at", "14:12", "--inline-all"],
        ),
        (CALLED_BY_AN_ANNOTATION_TOO_EARLY, ["inline-function", "--at", "2:12"]),
    ],
    ids=["starred-tuple", "decorator", "annotations", "unbound"],
)
def test_nothing_breaks_on_the_version_that_the_project_is_checked_against(
    project, program, command
):
    python = python_for((3, 8))
    write_program(project, program, (3, 8))
    before = outcome_of(python, project / "app.py")

    location = ["--workspace", str(project), "--file", "app.py"]
    code = cli.main([*command, *location, "--experimental", "--apply"])

    assert code == cli.EXIT_REFUSED
    assert outcome_of(python, project / "app.py") == before
    assert (project / "app.py").read_text(encoding="utf-8") == program


# --------------------------------------------------------------------------------------------------------------------
# Starting it
# --------------------------------------------------------------------------------------------------------------------

RENAME = ["rename", "--file", "app.py", "--at", "1:1", "--new-name", "total"]


@pytest.mark.parametrize("version", VERSIONS, ids=name_of)
def test_the_command_runs_with_every_version_that_is_installed(project, capfd, version):
    python_for(version)
    write_program(project, "count = 1\nprint(count)\n", version)

    code = cli.main([*RENAME, "--workspace", str(project), "--apply"])

    # As from any program, the line ends with \r\n on Windows.
    printed = capfd.readouterr().out.splitlines()
    assert (code, printed) == (0, ["applied changes to 1 file(s)"])
    assert (project / "app.py").read_text(encoding="utf-8") == (
        "total = 1\nprint(total)\n"
    )


def another_installed_version():
    for version in reversed(VERSIONS):
        if version != RUNNING_VERSION:
            try:
                other_python.find_python(ChosenVersion(version, "the test"))
            except RefusalError:
                continue
            return version
    return pytest.skip("needs a second version of Python")


def bytes_printed(project, version, *more):
    """By a process of its own, which starts the other Python when the version is not the running one."""
    save_version(project, version)
    command = [sys.executable, "-m", "riktigrefactor", *RENAME, *more]
    done = subprocess.run(
        [*command, "--workspace", str(project)],
        capture_output=True,
        check=False,
    )
    return done.returncode, done.stdout, done.stderr


@pytest.mark.parametrize("more", [[], ["--json"]], ids=["diff", "json"])
def test_the_other_python_prints_the_same_bytes(project, more):
    other = another_installed_version()
    write_program(project, "count = 1\nprint(count)\n", RUNNING_VERSION)
    direct = bytes_printed(project, RUNNING_VERSION, *more)
    assert direct[0] == 0
    assert bytes_printed(project, other, *more) == direct


def test_the_exit_code_and_json_are_those_of_the_other_python(project, capfd):
    write_program(project, "def (:\n", another_installed_version())
    code = cli.main([*RENAME, "--workspace", str(project), "--json"])
    [reason] = json.loads(capfd.readouterr().out)["reasons"]
    assert (code, reason["code"]) == (cli.EXIT_ERROR, "file-not-parseable")


def test_the_mcp_server_answers_with_the_python_of_each_project(project, tmp_path):
    version = another_installed_version()
    prints_nothing_new = "wörter = 1\nprint(wörter)\n"
    write_program(project, prints_nothing_new, version)
    arguments = {
        "workspace": str(project),
        "location": {"file": "app.py", "selectionPattern": "^(wörter)"},
        "options": {"newName": "worte"},
    }
    result = mcp_tools.call_tool("rename", arguments)
    assert not result["isError"]
    assert len(result["structuredContent"]["edits"]) == 2

    save_version(project, RUNNING_VERSION)
    assert mcp_tools.call_tool("rename", arguments) == result


def test_doctor_loads_the_workspace_with_the_chosen_python(project, capfd, monkeypatch):
    monkeypatch.setenv("CI", "1")
    version = another_installed_version()
    write_program(project, "count = 1\n", version)
    assert cli.main(["doctor", "--workspace", str(project)]) == 0
    printed = capfd.readouterr().out
    assert f"loads with Python {name_of(version)}" in printed
    assert f"Python to check against: {name_of(version)}, from" in printed


def test_doctor_says_what_chose_the_version_as_the_python_that_read_it(
    project, capfd, monkeypatch
):
    """Before Python 3.11, there is no reader for all of TOML."""
    monkeypatch.setenv("CI", "1")
    version = another_installed_version()
    write_program(project, "count = 1\n", version)
    chosen = ChosenVersion(version, "what the first Python read")
    monkeypatch.setattr(cli, "choose_version", lambda workspace, option: chosen)
    assert cli.main(["doctor", "--workspace", str(project)]) == 0
    line = f"Python to check against: {name_of(version)}, from what the first Python read\n"
    assert line in capfd.readouterr().out.replace("\r\n", "\n")


def test_modules_beside_the_package_are_not_imported(project, tmp_path, capfd):
    """An installed riktig-py is in site-packages, where a backport could take the place of a standard module."""
    version = another_installed_version()
    if version < (3, 7):
        pytest.skip("needs a second version of Python that runs the source")
    write_program(project, "count = 1\n", version)
    site_packages = tmp_path / "site-packages"
    package = other_python._PACKAGE
    if package.parent.name == "older-python":
        pytest.skip("the copy is never in site-packages")
    shutil.copytree(
        str(package),
        str(site_packages / package.name),
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    (site_packages / "dataclasses.py").write_text("raise SystemExit('backport')\n")
    code = subprocess.call(
        [
            sys.executable,
            "-c",
            f"import sys; sys.path.append({str(site_packages)!r}); from riktigrefactor import cli; sys.exit(cli.main(sys.argv[1:]))",
            *RENAME,
            "--workspace",
            str(project),
        ]
    )
    assert code == 0, capfd.readouterr().err


# --------------------------------------------------------------------------------------------------------------------
# Finding it
# --------------------------------------------------------------------------------------------------------------------


def stand_in(directory, name, version):
    """A program that says that it is this version of Python."""
    directory.mkdir(parents=True, exist_ok=True)
    program = directory / name
    program.write_text(
        f'#!/bin/sh\nprintf "%s %s" "{name_of(version)}" "$0"\n',
        encoding="utf-8",
    )
    program.chmod(0o755)
    return str(program)


@pytest.fixture
def nothing_installed(monkeypatch):
    for variable in ("RIKTIG_PYTHON", "VIRTUAL_ENV"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("PATH", "")
    return monkeypatch


def found(version):
    return other_python.find_python(ChosenVersion(version, "the test")).executable


posix_only = pytest.mark.skipif(
    sys.platform == "win32", reason="the stand-ins are shell scripts"
)


@posix_only
def test_where_it_looks_in_order(nothing_installed, tmp_path):
    set_variable = nothing_installed.setenv
    on_path = stand_in(tmp_path / "bin", "python3", (3, 9))
    set_variable("PATH", str(tmp_path / "bin"))
    assert found((3, 9)) == on_path
    exact = stand_in(tmp_path / "bin", "python3.9", (3, 9))
    assert found((3, 9)) == exact
    active = stand_in(tmp_path / "venv" / "bin", "python", (3, 9))
    set_variable("VIRTUAL_ENV", str(tmp_path / "venv"))
    assert found((3, 9)) == active
    given = stand_in(tmp_path / "given", "mine", (3, 9))
    set_variable("RIKTIG_PYTHON", given)
    assert found((3, 9)) == given


@posix_only
def test_a_python_of_another_version_is_passed_over(nothing_installed, tmp_path):
    other = stand_in(tmp_path / "given", "mine", (3, 11))
    nothing_installed.setenv("RIKTIG_PYTHON", other)
    right = stand_in(tmp_path / "bin", "python3.9", (3, 9))
    nothing_installed.setenv("PATH", str(tmp_path / "bin"))
    assert found((3, 9)) == right


@posix_only
def test_no_program_of_the_current_directory_is_run(nothing_installed, tmp_path):
    stand_in(tmp_path, "python3.9", (3, 9))
    nothing_installed.chdir(str(tmp_path))
    nothing_installed.setenv("PATH", os.pathsep.join(["", "."]))
    with pytest.raises(RefusalError):
        found((3, 9))


def refusal(version):
    with pytest.raises(RefusalError) as raised:
        found(version)
    assert raised.value.code == "python-not-available"
    return f"{raised.value.message} {raised.value.suggestion}"


def test_when_it_is_not_installed_it_says_how_to_get_it(nothing_installed):
    assert "`uv python install 3.9`" in refusal((3, 9))
    assert "pyenv or conda" in refusal((3, 7))
    assert "RIKTIG_PYTHON" in refusal((3, 9))


@pytest.mark.parametrize("version", [(2, 7), (3, 4), (4, 0)], ids=name_of)
def test_a_version_that_riktig_does_not_run_on(version):
    assert "Python 3.5 and later" in refusal(version)


class TestWhichCopyOfTheCode:
    @pytest.fixture
    def installed(self, tmp_path, monkeypatch):
        def install(place, *, with_the_copy):
            package = tmp_path / place / "riktigrefactor"
            package.mkdir(parents=True, exist_ok=True)
            if with_the_copy:
                (tmp_path / "older-python" / "riktigrefactor").mkdir(
                    parents=True, exist_ok=True
                )
            monkeypatch.setattr(other_python, "_PACKAGE", package)

            def place_for(version):
                found = other_python._package_for(version)
                return found and found.relative_to(tmp_path).as_posix()

            return place_for

        return install

    def test_npm(self, installed):
        for place in ("src", "older-python"):
            place_for = installed(place, with_the_copy=True)
            assert place_for((3, 7)) == "src/riktigrefactor"
            assert place_for((3, 6)) == "older-python/riktigrefactor"

    def test_pip(self, installed):
        place_for = installed("lib/site-packages", with_the_copy=False)
        assert place_for((3, 7)) == "lib/site-packages/riktigrefactor"
        assert place_for((3, 6)) is None

    def test_pip_has_no_python_3_6_and_says_what_has(self, installed):
        installed("lib/site-packages", with_the_copy=False)
        assert "npm install -g riktig-py" in refusal((3, 6))
