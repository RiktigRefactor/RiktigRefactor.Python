"""Which version of Python a workspace is checked against, and the refusal when nothing says."""

import json
import re
import subprocess
import textwrap
from pathlib import Path

import pytest
from inline_approval import verify_inline

from riktigrefactor import cli, mcp_tools, python_version
from riktigrefactor.protocol import RefusalError, RequestMistakeError
from riktigrefactor.python_version import (
    RUNNING_VERSION,
    choose_version,
    name_of,
)

pytestmark = pytest.mark.projects_name_their_python

RUNNING = name_of(RUNNING_VERSION)


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    (root / "app.py").write_text("count = 1\nprint(count)\n", encoding="utf-8")
    return root


def write(root, files):
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text, encoding="utf-8")


def requires(specifier):
    return f'[project]\nname = "shop"\nrequires-python = "{specifier}"\n'


def setting(version):
    return f'[tool.riktig]\npython = "{version}"\n'


def own_file(version):
    return f'python = "{version}"\n'


def poetry(constraint):
    return f'[tool.poetry.dependencies]\npython = "{constraint}"\n'


def setup_py(argument):
    return f"from setuptools import setup\nsetup(name='shop', python_requires={argument})\n"


def setup_cfg(specifier):
    return f"[options]\npython_requires = {specifier}\n"


def chosen(root, option=None):
    choice = choose_version(root, option)
    return "{} from {}".format(choice.name, choice.source.replace("\\", "/"))


def refusal(root):
    with pytest.raises(RefusalError) as raised:
        choose_version(root, None)
    assert raised.value.code == "python-version-needed"
    text = f"{raised.value.message}\nsuggestion: {raised.value.suggestion}"
    return text.replace(str(root.resolve()), "<project>").replace("\\", "/")


def refusal_that_suggests_the_running_version(root):
    """With RUNNING for the version, which must not be used for a project that names versions itself."""
    return re.sub(rf"\b{re.escape(RUNNING)}\b", "RUNNING", refusal(root))


@pytest.mark.parametrize(
    ("files", "expected"),
    [
        (
            {"pyproject.toml": requires("==3.8.*")},
            '3.8 from requires-python = "==3.8.*" in pyproject.toml',
        ),
        (
            {"pyproject.toml": poetry("~3.8")},
            '3.8 from [tool.poetry.dependencies] python = "~3.8" in pyproject.toml',
        ),
        (
            {"setup.py": setup_py("'==3.8.5'")},
            '3.8 from python_requires = "==3.8.5" in setup.py',
        ),
        (
            {"setup.cfg": setup_cfg("~=3.8.0")},
            '3.8 from python_requires = "~=3.8.0" in setup.cfg',
        ),
        (
            {"pyproject.toml": setting("3.8")},
            '3.8 from [tool.riktig] python = "3.8" in pyproject.toml',
        ),
        (
            {"riktig.toml": own_file("3.8.5")},
            '3.8 from python = "3.8.5" in riktig.toml',
        ),
    ],
)
def test_the_project_names_one_version(project, files, expected):
    write(project, files)
    assert chosen(project) == expected


def test_the_option_wins_over_the_setting_and_the_setting_over_the_exact_version(
    project,
):
    write(project, {"pyproject.toml": requires("==3.8.*")})
    assert chosen(project).startswith("3.8 from requires-python")
    write(project, {"pyproject.toml": requires("==3.8.*") + setting("3.9")})
    assert chosen(project).startswith("3.9 from [tool.riktig]")
    assert chosen(project, "3.10") == "3.10 from the option --python"


def test_the_option_works_with_files_that_cannot_be_read(project):
    write(project, {"pyproject.toml": "[project", "riktig.toml": "python = 3.8"})
    assert chosen(project, "3.8") == "3.8 from the option --python"


@pytest.mark.parametrize("option", ["", "3", "py38", ">=3.8", "3.8.*", "latest"])
def test_an_option_that_is_not_a_version_is_a_mistake(project, option):
    with pytest.raises(RequestMistakeError, match="is not a version of Python"):
        choose_version(project, option)


def test_a_range(project):
    """
    riktig-py checks a change against one version of Python, and the project does not name one: requires-python = ">=3.9,<4" in pyproject.toml allows several.
    suggestion: To check against Python 3.9, the lowest that pyproject.toml allows, set the option "python": "3.9" (--python 3.9). To save it for the project, add to <project>/pyproject.toml:
    [tool.riktig]
    python = "3.9"
    """
    write(project, {"pyproject.toml": requires(">=3.9,<4")})
    verify_inline(refusal(project))


def test_a_project_that_says_nothing(project):
    """
    riktig-py checks a change against one version of Python, and the project does not name one: no pyproject.toml, setup.cfg, or setup.py says which.
    suggestion: If the project runs on Python RUNNING, as riktig-py does now, set the option "python": "RUNNING" (--python RUNNING). To save it for the project, create <project>/riktig.toml with:
    python = "RUNNING"
    """
    verify_inline(refusal_that_suggests_the_running_version(project))


def test_a_computed_value_in_setup_py(project):
    """
    riktig-py checks a change against one version of Python, and the project does not name one: python_requires in setup.py cannot be read.
    suggestion: If the project runs on Python RUNNING, as riktig-py does now, set the option "python": "RUNNING" (--python RUNNING). To save it for the project, create <project>/riktig.toml with:
    python = "RUNNING"
    """
    write(project, {"setup.py": setup_py("'==3.' + open('minor').read()")})
    verify_inline(refusal_that_suggests_the_running_version(project))


def test_a_setting_that_is_not_a_string(project):
    """
    [tool.riktig] python in pyproject.toml is not one version of Python.
    suggestion: Write the version there as a string, such as python = "RUNNING".
    """
    write(project, {"pyproject.toml": "[tool.riktig]\npython = 3.10\n"})
    verify_inline(refusal_that_suggests_the_running_version(project))


def test_projects_of_one_workspace_that_name_different_versions(project):
    """
    riktig-py checks a change against one version of Python, and the project does not name one: requires-python = "==3.9.*" in api/pyproject.toml means Python 3.9; python_requires = "==3.8.*" in web/setup.cfg means Python 3.8; the rest of the workspace does not say.
    suggestion: To check against Python 3.9, the lowest that api/pyproject.toml allows, set the option "python": "3.9" (--python 3.9). To save it for the project, create <project>/riktig.toml with:
    python = "3.9"
    """
    write(
        project,
        {
            "api/pyproject.toml": requires("==3.9.*"),
            "web/setup.cfg": setup_cfg("==3.8.*"),
        },
    )
    verify_inline(refusal(project))


@pytest.mark.parametrize(
    "files",
    [
        {"pyproject.toml": requires("")},
        {"pyproject.toml": requires("three")},
        {"pyproject.toml": "[project"},
        {"pyproject.toml": "[tool.black]\nline-length = 100\n"},
        {"pyproject.toml": requires("==3.8.*"), "setup.cfg": setup_cfg(">=3.8")},
        {"pyproject.toml": requires("==3.8.*"), "riktig.toml": "python = "},
        {"pyproject.toml": setting("3.8"), "riktig.toml": own_file("3.9")},
        {"setup.py": "print 'python_requires'\n"},
        {"setup.cfg": "python_requires = ==3.8.*\n"},
    ],
)
def test_nothing_that_names_one_version_for_sure(project, files):
    write(project, files)
    assert "suggestion: " in refusal(project)


FILES = ["pyproject.toml", "riktig.toml", "setup.py", "setup.cfg"]


@pytest.mark.parametrize("name", FILES)
@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"\xff\xfe\x00",
        b"\x00python_requires",
        b"python_requires = " + b"(" * 5000,
        b"python_requires = " + b"-" * 50000 + b"1",
        b"python = " + b"[" * 50000,
        b'python = "3.' + b"9" * 5000 + b'"',
        b'[project]\nrequires-python = "==3.' + b"9" * 5000 + b'"',
        b"[options]\npython_requires = %(x)s",
    ],
    ids=range(9),
)
def test_an_odd_file_is_refused_and_does_not_crash(project, name, content):
    (project / name).write_bytes(content)
    assert "suggestion: " in refusal(project)


@pytest.mark.parametrize("name", FILES)
def test_a_file_that_cannot_be_opened_is_refused(project, name, monkeypatch):
    write(project, {name: ""})

    def fail(path):
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(Path, "read_bytes", fail)
    refusal(project)


def test_without_a_lowest_version_the_running_one_is_the_suggestion(project):
    write(project, {"pyproject.toml": requires("<4")})
    assert f'"python": "{RUNNING}"' in refusal(project)


def test_the_suggestion_is_a_version_that_riktig_can_use(project):
    write(project, {"pyproject.toml": requires(">=2.7")})
    assert '"python": "3.5"' in refusal(project)


SETUP = "from setuptools import setup\n"


@pytest.mark.parametrize(
    "text",
    [
        SETUP + "setup(python_requires='==3.8.*')\n",
        "from distutils.core import setup\nsetup(python_requires='==3.8.*')\n",
        "import setuptools\nsetuptools.setup(python_requires='==3.8.*')\n",
        "import distutils.core\ndistutils.core.setup(python_requires='==3.8.*')\n",
        "try:\n    from setuptools import setup\nexcept ImportError:\n    from distutils.core import setup\n"
        "setup(python_requires='==3.8.*')\n",
        "# python_requires is that of the server\n"
        + SETUP
        + "setup(python_requires='==3.8.*')\n",
        SETUP
        + "def readme(**options): return open('R', **options).read()\nsetup(python_requires='==3.8.*')\n",
    ],
    ids=range(7),
)
def test_the_call_of_setup_names_the_version(project, text):
    write(project, {"setup.py": text})
    assert chosen(project) == '3.8 from python_requires = "==3.8.*" in setup.py'


@pytest.mark.parametrize(
    "text",
    [
        "def note(python_requires): pass\nnote(python_requires='==3.8.*')\n"
        + SETUP
        + "setup(**{'python_requires': '==3.9.*'})\n",
        SETUP + "other(python_requires='==3.8.*')\nsetup()\n",
        SETUP + "setup(python_requires='==3.8.*', **more)\n",
        SETUP + "setup(python_requires='==3.8.*')\nsetup()\n",
        SETUP
        + "setup(python_requires='==3.8.*')\nsettings = {'python_requires': ''}\n",
        SETUP
        + "setup(python_requires='==3.8.*')\ndistribution.python_requires = '==3.9.*'\n",
        SETUP
        + "from functools import partial\nsetup = partial(setup)\nsetup(python_requires='==3.8.*')\n",
        SETUP + "run = setup\nsetup(python_requires='==3.8.*')\n",
        "from setuptools import setup as run\nrun(python_requires='==3.8.*')\n",
        "from ours import setup\nsetup(python_requires='==3.8.*')\n",
        SETUP + "from ours import *\nsetup(python_requires='==3.8.*')\n",
        "import setuptools as s\ns.setup(python_requires='==3.8.*')\n",
        "import ours\nours.setup(python_requires='==3.8.*')\n",
        "import setuptools\nsetuptools.setup = f\nsetuptools.setup(python_requires='==3.8.*')\n",
        "def setup(**k): pass\nsetup(python_requires='==3.8.*')\n",
    ],
    ids=range(15),
)
def test_a_setup_py_that_may_set_the_version_in_another_way_cannot_be_read(
    project, text
):
    write(project, {"setup.py": text})
    assert "python_requires in setup.py cannot be read" in refusal(project)


def test_a_setup_py_that_may_set_the_version_out_of_sight_is_no_match_for_another_file(
    project,
):
    exact = requires("==3.8.*")
    write(project, {"pyproject.toml": exact, "setup.py": SETUP + "setup(**settings)\n"})
    assert "python_requires in setup.py cannot be read" in refusal(project)
    write(project, {"pyproject.toml": exact, "setup.py": SETUP + "setup(name='x')\n"})
    assert chosen(project).startswith("3.8 ")


def test_setup_py_is_not_run(project):
    write(project, {"setup.py": "raise SystemExit\n" + setup_py("'==3.8.*'")})
    assert chosen(project).startswith("3.8 ")


class TestSeveralProjects:
    def test_they_agree(self, project):
        exact = requires("==3.8.*")
        write(project, {"pyproject.toml": exact, "web/pyproject.toml": exact})
        assert chosen(project).startswith("3.8 ")

    def test_one_allows_more(self, project):
        write(
            project,
            {
                "pyproject.toml": requires("==3.8.*"),
                "web/pyproject.toml": requires(">=3.8"),
            },
        )
        assert "web/pyproject.toml allows several" in refusal(project)

    def test_a_setting_at_the_root_serves_them_all(self, project):
        write(
            project,
            {
                "riktig.toml": own_file("3.8"),
                "api/pyproject.toml": requires("==3.9.*"),
                "web/pyproject.toml": requires(">=3.10"),
            },
        )
        assert chosen(project).startswith("3.8 ")

    def test_a_setting_of_one_does_not_serve_the_others(self, project):
        write(
            project,
            {
                "pyproject.toml": requires(">=3.8"),
                "web/pyproject.toml": setting("3.8"),
            },
        )
        assert "requires-python" in refusal(project)

    def test_their_settings_differ(self, project):
        write(
            project,
            {"riktig.toml": own_file("3.8"), "web/riktig.toml": own_file("3.9")},
        )
        assert "web/riktig.toml means Python 3.9" in refusal(project)

    def test_one_that_says_nothing_takes_the_version_around_it(self, project):
        write(
            project,
            {
                "pyproject.toml": requires("==3.8.*"),
                "web/pyproject.toml": "[tool.black]\n",
            },
        )
        assert chosen(project).startswith("3.8 ")

    @pytest.mark.parametrize(
        "directory", ["node_modules/node-gyp/gyp", "build/lib", "dist", ".tox/py", ".x"]
    )
    def test_projects_in_skipped_directories_do_not_count(self, project, directory):
        write(
            project,
            {
                "pyproject.toml": requires("==3.8.*"),
                f"{directory}/pyproject.toml": requires(">=3.6"),
            },
        )
        assert chosen(project).startswith("3.8 ")

    def test_projects_in_virtual_environments_do_not_count(self, project):
        write(
            project,
            {
                "pyproject.toml": requires("==3.8.*"),
                "env/pyvenv.cfg": "",
                "env/pyproject.toml": requires(">=3.10"),
            },
        )
        assert chosen(project).startswith("3.8 ")


class TestAboveTheWorkspace:
    def test_the_repository_names_the_version(self, project):
        subprocess.run(["git", "init", "-q", str(project)], check=True)  # noqa: S607
        write(project, {"pyproject.toml": setting("3.8"), "scripts/run.py": ""})
        assert chosen(project / "scripts").startswith("3.8 ")

    def test_nothing_above_the_repository_counts(self, project):
        subprocess.run(["git", "init", "-q", str(project)], check=True)  # noqa: S607
        write(project.parent, {"riktig.toml": own_file("3.8")})
        assert "does not name one" in refusal(project)

    def test_a_part_of_a_project_is_the_first_thing_to_correct(self, project):
        write(
            project,
            {"pyproject.toml": requires(">=3.8"), "src/shop/__init__.py": ""},
        )
        with pytest.raises(RequestMistakeError, match="only a part of a project"):
            choose_version(project / "src", None)


RENAME = ["rename", "--file", "app.py", "--at", "1:1", "--new-name", "total"]


def test_the_command_refuses_before_it_reads_the_code(project, capsys):
    (project / "app.py").write_text("def (:\n", encoding="utf-8")
    code = cli.main([*RENAME, "--workspace", str(project), "--apply"])
    assert code == cli.EXIT_REFUSED
    assert "refused [python-version-needed]: " in capsys.readouterr().err


def test_doing_what_the_suggestion_says_once_is_enough(project, capsys):
    command = [*RENAME, "--workspace", str(project), "--json"]
    assert cli.main(command) == cli.EXIT_REFUSED
    [reason] = json.loads(capsys.readouterr().out)["reasons"]
    options = re.search(r"\((--python \S+)\)", reason["suggestion"]).group(1).split()
    assert cli.main([*command, *options]) == cli.EXIT_SUCCESS

    file, _, line = reason["suggestion"].partition("create ")[2].partition(" with:\n")
    assert file == str(project.resolve() / "riktig.toml")
    write(project, {"riktig.toml": line})
    assert cli.main(command) == cli.EXIT_SUCCESS


def test_an_option_of_the_command_that_is_not_a_version(project, capsys):
    code = cli.main([*RENAME, "--workspace", str(project), "--python", "py38"])
    assert code == cli.EXIT_ERROR
    assert "'py38' is not a version of Python" in capsys.readouterr().err


def rename_with_mcp(project, **options):
    arguments = {
        "workspace": str(project),
        "location": {"file": "app.py", "selectionPattern": "(count) ="},
        "options": dict(options, newName="total"),
    }
    return mcp_tools.call_tool("rename", arguments)


def test_the_mcp_tool_refuses_without_a_version_and_takes_the_option(project):
    refused = rename_with_mcp(project)
    [reason] = refused["structuredContent"]["reasons"]
    assert refused["isError"]
    assert reason["code"] == "python-version-needed"
    result = rename_with_mcp(project, python=RUNNING)["structuredContent"]
    assert result["status"] == "success"
    assert f'"python":"{RUNNING}"' in result["commit"]["trailer"]


def test_the_mcp_tool_takes_each_project_with_its_own_version(project, tmp_path):
    write(project, {"riktig.toml": own_file(RUNNING)})
    other = tmp_path / "other"
    write(other, {"app.py": "count = 1\n", "riktig.toml": own_file("2.7")})
    assert not rename_with_mcp(project)["isError"]
    [reason] = rename_with_mcp(other)["structuredContent"]["reasons"]
    assert reason["code"] == "python-not-available"


def test_commands_that_only_read_need_no_version(project, capsys, monkeypatch):
    monkeypatch.chdir(str(project))
    for command in (["explain-refusal", "no-symbol"], ["skill"], ["install"]):
        assert cli.main(command) == cli.EXIT_SUCCESS
    monkeypatch.setenv("CI", "1")
    assert cli.main(["doctor", "--workspace", "."]) == cli.EXIT_SUCCESS
    assert (
        "Python to check against: a refactoring would be refused with [python-version-needed]"
        in capsys.readouterr().out
    )


@pytest.mark.parametrize(
    "text",
    [
        '[[project]]\nrequires-python = "==3.8.*"\n',
        'project = "==3.8.*"\n',
        "tool = 1\n",
        "[tool]\npoetry = [1]\nriktig = 3.8\n",
        "[project]\nrequires-python = [3.8]\nscripts = 1\n",
        "[tool.poetry]\ndependencies = []\nscripts = [{}]\n",
        "[[tool.riktig]]\npython = '3.8'\n",
    ],
    ids=range(7),
)
def test_an_odd_shape_of_pyproject_is_reported_and_refused(
    project, capsys, monkeypatch, text
):
    monkeypatch.setenv("CI", "1")
    write(project, {"pyproject.toml": text})
    assert cli.main(["doctor", "--workspace", str(project)]) == cli.EXIT_SUCCESS
    assert "[python-version-needed]" in capsys.readouterr().out
    command = [*RENAME, "--workspace", str(project)]
    assert cli.main(command) == cli.EXIT_REFUSED
    assert cli.main([*command, "--python", RUNNING]) == cli.EXIT_SUCCESS


def test_doctor_says_which_version_and_where_it_comes_from(
    project, capsys, monkeypatch
):
    monkeypatch.setenv("CI", "1")
    write(project, {"pyproject.toml": setting(RUNNING)})
    assert cli.main(["doctor", "--workspace", str(project)]) == cli.EXIT_SUCCESS
    assert (
        f'Python to check against: {RUNNING}, from [tool.riktig] python = "{RUNNING}" in pyproject.toml\n'
        in capsys.readouterr().out
    )


def test_a_setting_alone_is_read_the_same_with_the_scanner_for_older_python(
    project, monkeypatch
):
    from riktigrefactor.toml_values import tables_with_simple_strings

    monkeypatch.setattr(python_version, "read_toml", tables_with_simple_strings)
    write(
        project,
        {
            "pyproject.toml": textwrap.dedent("""\
                [project]
                requires-python = ">=3.8"
                dependencies = ["a", "b"]
                [tool.riktig]
                python = "3.8"
                """)
        },
    )
    assert chosen(project).startswith("3.8 ")
