"""Which minor versions of Python a version specifier allows."""

import pytest

from riktigrefactor.version_specifiers import SpecifierError, minor_versions_allowed


@pytest.mark.parametrize(
    "specifier",
    [
        "==3.8",
        "== 3.8",
        "==3.8.*",
        "==3.8.5",
        "===3.8.5",
        "~=3.8.0",
        "~=3.8.5",
        ">=3.8,<3.9",
        ">=3.8.2, <3.9",
        ">=3.8,<=3.8",
        ">=3.8,<3.10,!=3.9.*",
        "3.8",
        "3.8.*",
        "~3.8",
        "~3.8.2",
        "==3.8.0rc1 || ==3.8.*",
    ],
)
def test_one_version(specifier):
    assert minor_versions_allowed(specifier) == ((3, 8),)


@pytest.mark.parametrize(
    ("specifier", "lowest"),
    [
        (">=3.8", (3, 8)),
        (">=3.8.*", (3, 8)),
        (">=3.8.1,<4", (3, 8)),
        (">=3.8,", (3, 8)),
        (">3.8", (3, 8)),  # allows 3.8.1
        (">=3.14.0rc1", (3, 14)),
        ("~=3.8", (3, 8)),
        ("^3.8", (3, 8)),
        ("~3", (3, 0)),
        ("^3.8 || ^3.10", (3, 8)),
        (">=3.8 <3.12", (3, 8)),
        (">=3.8\n<3.12", (3, 8)),
        ("!=3.8.0,!=3.8.1,>=3.8", (3, 8)),
        ("!=3.8.*,>=3.8", (3, 9)),
        (">=3.10", (3, 10)),
        (">=2.7,!=3.0.*,!=3.1.*", (2, 7)),
        ("<4", (2, 0)),
        ("!=3.9.7", (2, 0)),
        ("*", (2, 0)),
    ],
)
def test_several_versions(specifier, lowest):
    allowed = minor_versions_allowed(specifier)
    assert len(allowed) > 1
    assert allowed[0] == lowest


@pytest.mark.parametrize(
    "specifier",
    [
        "three",
        ">=3.8 and <4",
        "~=3",
        "~=3.8.*",
        ">=3.x",
        "3.8 - 3.9",
        "==3.8.5.1",
        ">=3.9,<3.8",
        "=>3.8",
        ">=٣.٨",
    ],
)
def test_a_specifier_that_is_not_understood_or_allows_nothing(specifier):
    with pytest.raises(SpecifierError):
        minor_versions_allowed(specifier)
