"""The setting for tests that start the tool as a user does, so that it checks against the Python that runs the tests."""

from riktigrefactor.python_version import RUNNING_VERSION, name_of

NAME_OF_RUNNING_VERSION = name_of(RUNNING_VERSION)


def save_the_running_version_for(project):
    text = f'python = "{NAME_OF_RUNNING_VERSION}"\n'
    (project / "riktig.toml").write_text(text, encoding="utf-8")
