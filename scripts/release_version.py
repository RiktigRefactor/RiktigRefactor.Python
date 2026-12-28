"""The version in main, which is the next one to release, for .github/workflows/publish.yml.

Usage: python3 scripts/release_version.py check [X.Y.Z]
           fails unless X.Y.Z, or without it the version in main, is above the latest release on origin
       python3 scripts/release_version.py set X.Y.Z
           writes X.Y.Z into every file that holds the version
       python3 scripts/release_version.py bump-after-release X.Y.Z
           writes the patch after the release X.Y.Z, unless the version is already above that release

It needs no packages, and runs on Python 3.5, because the tests import it there too.
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Each pattern has the version between its two groups.
PLACES_OF_THE_VERSION = [
    ("pyproject.toml", r'^(version = ")[^"]*(")'),
    ("src/riktigrefactor/version.py", r'^(VERSION = ")[^"]*(")'),
    ("package.json", r'^(  "version": ")[^"]*(")'),
]


def parse(version):
    """X.Y.Z as three numbers, so that 0.10.0 is above 0.9.0."""
    match = re.match(r"^(\d+)\.(\d+)\.(\d+)\Z", version)
    if match is None:
        sys.exit("bad version {}: expected X.Y.Z".format(version))
    return tuple(int(part) for part in match.groups())


def latest_release(tags_listing):
    """The highest tag vX.Y.Z in the output of `git ls-remote --tags`, or None. Tags of prereleases do not count."""
    releases = re.findall(r"refs/tags/v(\d+\.\d+\.\d+)$", tags_listing, re.MULTILINE)
    return max(releases, key=parse) if releases else None


def check_is_above_latest_release(version, tags_listing):
    released = latest_release(tags_listing)
    if released is not None and parse(version) <= parse(released):
        sys.exit(
            "cannot publish {}: it is not above the latest release, {}. "
            "Raise the version in main, or release a higher one.".format(
                version, released
            )
        )


def version_in_main(root):
    name, pattern = PLACES_OF_THE_VERSION[0]
    text = (root / name).read_text(encoding="utf-8")
    match = re.search(pattern, text, re.MULTILINE)
    if match is None:
        sys.exit("no version in " + name)
    return text[match.end(1) : match.start(2)]


def set_version(root, version):
    parse(version)
    for name, pattern in PLACES_OF_THE_VERSION:
        path = root / name
        # newline="" keeps the line endings as they are.
        with path.open(encoding="utf-8", newline="") as file:
            text = file.read()
        new_text, count = re.subn(
            pattern, r"\g<1>" + version + r"\g<2>", text, flags=re.MULTILINE
        )
        if count != 1:
            sys.exit("expected one version in {}, found {}".format(name, count))
        with path.open("w", encoding="utf-8", newline="") as file:
            file.write(new_text)


def bump_after_release(root, released):
    if parse(version_in_main(root)) > parse(released):
        return
    major, minor, patch = parse(released)
    set_version(root, "{}.{}.{}".format(major, minor, patch + 1))


def tags_on_origin(root):
    """Asks origin, because the checkout in CI has no tags."""
    command = ["git", "ls-remote", "--tags", "origin"]
    return subprocess.check_output(command, cwd=str(root), universal_newlines=True)


def main(arguments, root=ROOT):
    command, versions = arguments[:1], arguments[1:]
    if command == ["check"] and len(versions) <= 1:
        # The workflow passes an empty version for a prerelease.
        version = "".join(versions) or version_in_main(root)
        check_is_above_latest_release(version, tags_on_origin(root))
    elif command == ["set"] and len(versions) == 1:
        set_version(root, versions[0])
    elif command == ["bump-after-release"] and len(versions) == 1:
        bump_after_release(root, versions[0])
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
