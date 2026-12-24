"""Names that common frameworks look up in a module, or import from it, by convention.

The names of unittest and pytest are in names_of_test_frameworks.py. A name counts in every module, whether or not the
workspace mentions the framework: what loads the module can be outside it, as `flask run` and a plugin loader are.
"""

from __future__ import annotations

_NAMES_BY_FRAMEWORK = {
    "Alembic": "downgrade upgrade",
    "Blender": "register unregister",
    "Celery": "app celery",
    "discord.py": "setup teardown",
    "Django": "app_name default_app_config handler400 handler403 handler404 handler500 urlpatterns",
    "Flask": "app application create_app make_app",
    "Gunicorn": (
        "child_exit nworkers_changed on_exit on_reload on_starting post_fork post_request post_worker_init pre_exec "
        "pre_fork pre_request ssl_context when_ready worker_abort worker_exit worker_int"
    ),
    "IPython": "load_ipython_extension unload_ipython_extension",
    "mypy": "plugin",
    "nose": "setUp setUpPackage setup setup_package tearDown tearDownPackage teardown teardown_package",
    "Pylint": "load_configuration register",
    "Pyramid": "includeme",
    "QGIS": "classFactory",
    "setuptools": "additional_tests",
    "Sphinx": "setup",
    "Sublime Text": "plugin_loaded plugin_unloaded",
    "a build frontend (PEP 517)": (
        "build_editable build_sdist build_wheel get_requires_for_build_editable get_requires_for_build_sdist "
        "get_requires_for_build_wheel prepare_metadata_for_build_editable prepare_metadata_for_build_wheel"
    ),
    "a WSGI server": "application",
}


def framework_name_role(name: str) -> str | None:
    """What a module-level name does because of its spelling alone, for one of the frameworks."""
    frameworks = [
        framework
        for framework, names in _NAMES_BY_FRAMEWORK.items()
        if name in names.split()
    ]
    return f"as {name}, for {' or '.join(frameworks)}" if frameworks else None
