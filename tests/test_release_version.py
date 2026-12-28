"""scripts/release_version.py, with which the publish workflow checks and raises the version."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "scripts" / "release_version.py"
_spec = importlib.util.spec_from_file_location("release_version", str(SCRIPT))
release_version = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(release_version)


def tags(*names):
    """What `git ls-remote --tags` prints for tags of these names."""
    return "".join(f"0123abc\trefs/tags/{name}\n" for name in names)


def test_the_latest_release_is_the_highest_number_not_the_last_text():
    assert release_version.latest_release(tags("v0.9.0", "v0.10.0")) == "0.10.0"


def test_tags_of_prereleases_are_not_releases():
    listing = tags("v0.3.0", "v0.4.0a169", "v0.4.0-ci.225")

    assert release_version.latest_release(listing) == "0.3.0"


def test_it_refuses_to_publish_a_version_below_the_latest_release():
    with pytest.raises(SystemExit) as refusal:
        release_version.check_is_above_latest_release("0.2.1", tags("v0.2.0", "v0.3.0"))

    assert str(refusal.value) == (
        "cannot publish 0.2.1: it is not above the latest release, 0.3.0. "
        "Raise the version in main, or release a higher one."
    )


def test_it_refuses_to_publish_the_latest_release_again():
    with pytest.raises(SystemExit):
        release_version.check_is_above_latest_release("0.3.0", tags("v0.3.0"))


def test_it_accepts_a_version_above_the_latest_release():
    release_version.check_is_above_latest_release("0.4.0", tags("v0.3.0"))


@pytest.fixture
def project(tmp_path):
    """The files that hold the version, at 0.3.0."""
    (tmp_path / "src" / "riktigrefactor").mkdir(parents=True)
    write(tmp_path / "pyproject.toml", '[project]\nversion = "0.3.0"\n')
    write(tmp_path / "src/riktigrefactor/version.py", 'VERSION = "0.3.0"\n')
    write(tmp_path / "package.json", '{\n  "version": "0.3.0"\n}\n')
    return tmp_path


def write(path, text):
    path.write_text(text, encoding="utf-8")


def read(path):
    return path.read_text(encoding="utf-8")


def test_after_a_release_every_file_gets_the_next_patch(project):
    release_version.main(["bump-after-release", "0.3.0"], root=project)

    assert read(project / "pyproject.toml") == '[project]\nversion = "0.3.1"\n'
    assert read(project / "src/riktigrefactor/version.py") == 'VERSION = "0.3.1"\n'
    assert read(project / "package.json") == '{\n  "version": "0.3.1"\n}\n'


def test_after_a_release_a_higher_version_stays(project):
    release_version.main(["set", "0.4.0"], root=project)

    release_version.main(["bump-after-release", "0.3.1"], root=project)

    assert read(project / "pyproject.toml") == '[project]\nversion = "0.4.0"\n'
