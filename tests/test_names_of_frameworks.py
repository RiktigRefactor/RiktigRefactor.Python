from __future__ import annotations

import pytest

from riktigrefactor.names_of_frameworks import framework_name_role
from riktigrefactor.workspace import SourceFile


def is_looked_up(name: str, path: str = "shop/order.py", text: str = "") -> bool:
    return framework_name_role(name, SourceFile(path, text)) is not None


@pytest.mark.parametrize(
    ("name", "path", "text"),
    [
        ("setup", "docs/conf.py", ""),
        ("setup", "shop/directive.py", "from sphinx.util.docutils import X\n"),
        ("setup", "bot/cog.py", "from discord.ext import commands\n"),
        ("setup", "tests/test_order.py", ""),
        ("upgrade", "migrations/versions/1a2b.py", "from alembic import op\n"),
        ("downgrade", "migrations/versions/1a2b.py", "down_revision = None\n"),
        ("urlpatterns", "shop/urls.py", ""),
        ("handler404", "shop/routes.py", "from django.urls import path\n"),
        ("app", "shop/web.py", "from flask import Flask\n"),
        ("application", "shop/wsgi.py", ""),
        ("post_fork", "deploy/gunicorn.conf.py", ""),
        ("task_build", "dodo.py", ""),
        ("plugin", "tools/check.py", "from mypy.plugin import Plugin\n"),
        ("register", "tools/lint.py", "from pylint.lint import PyLinter\n"),
    ],
)
def test_a_framework_looks_the_name_up_in_its_own_files_only(name, path, text):
    assert is_looked_up(name, path, text)
    assert not is_looked_up(name)


@pytest.mark.parametrize(
    "name",
    [
        "includeme",
        "load_ipython_extension",
        "classFactory",
        "plugin_loaded",
        "additional_tests",
        "get_requires_for_build_wheel",
    ],
)
def test_a_name_that_only_a_framework_uses_counts_in_every_file(name):
    assert is_looked_up(name)


def test_a_name_that_only_starts_like_one_does_not_count():
    assert not is_looked_up("setup_logging", "docs/conf.py")
    assert not is_looked_up("application_name", "shop/wsgi.py")
