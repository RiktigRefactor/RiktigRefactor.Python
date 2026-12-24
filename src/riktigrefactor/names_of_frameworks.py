"""Names that common frameworks look up in a module, or import from it, by convention.

The names of unittest and pytest are in names_of_test_frameworks.py. A name that only its framework would use, such as
`includeme`, counts in every module, since what loads the module can be outside the workspace. A name that ordinary code
uses too, such as `setup` or `app`, counts only in a file where the framework looks for it: one with the name of a file of
the framework, such as `conf.py`, or one that mentions the framework, as a plugin that imports it does.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from riktigrefactor.workspace import SourceFile

_ANY_FILE = ""


@dataclass(frozen=True)
class _Convention:
    framework: str
    names: str
    """A regular expression for the whole name."""
    file_names: str = r"(?!)"
    """A regular expression for the whole name of a file where the framework looks, without its directories."""
    mentions: str = r"(?!)"
    """A regular expression for what a file says, in any case, when it is for the framework."""

    def looks_up(self, name: str, file: SourceFile) -> bool:
        if re.fullmatch(self.names, name) is None:
            return False
        return (
            re.fullmatch(self.file_names, file.path.rpartition("/")[2]) is not None
            or re.search(self.mentions, file.text, re.IGNORECASE) is not None
        )


_CONVENTIONS = (
    _Convention(
        "Alembic",
        "upgrade|downgrade",
        mentions=r"\balembic\b|^down_revision\b|\ndown_revision\b",
    ),
    _Convention("Blender", "register|unregister", mentions=r"\bbpy\b"),
    _Convention("Celery", "app|celery", mentions=r"\bcelery\b"),
    _Convention("discord.py", "setup|teardown", mentions=r"\bdiscord\b"),
    _Convention(
        "Django",
        "app_name|handler(?:400|403|404|500)|urlpatterns",
        file_names=r"urls\.py",
        mentions=r"\bdjango\b",
    ),
    _Convention("Django", "default_app_config", mentions=_ANY_FILE),
    _Convention("doit", "task_.*|DOIT_CONFIG", file_names=r"dodo\.py"),
    _Convention("Flask", "app|application|create_app|make_app", mentions=r"\bflask\b"),
    _Convention(
        "Gunicorn",
        "child_exit|nworkers_changed|on_exit|on_reload|on_starting|post_fork|post_request|post_worker_init|pre_exec|"
        "pre_fork|pre_request|ssl_context|when_ready|worker_abort|worker_exit|worker_int",
        file_names=r".*gunicorn.*\.py",
        mentions=r"\bgunicorn\b",
    ),
    _Convention(
        "IPython",
        "load_ipython_extension|unload_ipython_extension",
        mentions=_ANY_FILE,
    ),
    _Convention("mypy", "plugin", mentions=r"\bmypy\b"),
    _Convention(
        "nose, or pytest before version 8",
        "setUp|setUpPackage|setup|setup_package|tearDown|tearDownPackage|teardown|teardown_package",
        file_names=r"test.*\.py|.*_tests?\.py|conftest\.py",
        mentions=r"\bnose\b",
    ),
    _Convention("Pylint", "load_configuration|register", mentions=r"\bpylint\b"),
    _Convention("Pyramid", "includeme", mentions=_ANY_FILE),
    _Convention("QGIS", "classFactory", mentions=_ANY_FILE),
    _Convention("setuptools", "additional_tests", mentions=_ANY_FILE),
    _Convention(
        "Sphinx", "setup", file_names=r"conf\.py", mentions=r"\b(?:sphinx|docutils)\b"
    ),
    _Convention("Sublime Text", "plugin_loaded|plugin_unloaded", mentions=_ANY_FILE),
    _Convention(
        "a build frontend (PEP 517)",
        "build_editable|build_sdist|build_wheel|get_requires_for_build_(?:editable|sdist|wheel)|"
        "prepare_metadata_for_build_(?:editable|wheel)",
        mentions=_ANY_FILE,
    ),
    _Convention(
        "a WSGI or ASGI server",
        "application",
        file_names=r"[wa]sgi\.py",
        mentions=r"\b[wa]sgi\b",
    ),
)


def framework_name_role(name: str, file: SourceFile) -> str | None:
    """What a global of the file does because of its spelling alone, for one of the frameworks."""
    frameworks = dict.fromkeys(
        convention.framework
        for convention in _CONVENTIONS
        if convention.looks_up(name, file)
    )
    return f"as {name}, for {' or '.join(frameworks)}" if frameworks else None
