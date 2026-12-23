"""Whether npm has a newer riktig-py, by the check of the specification's library-cli-mcp-and-editor-interfaces.md, "Newer versions".

The npm launcher (npm/newer-version.js) makes the same comparison for its notice; keep the two the same.
"""

from __future__ import annotations

import json
import re
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass

PACKAGE_NAME = "riktig-py"
DEFAULT_REGISTRY = "https://registry.npmjs.org/"
REGISTRY_TIMEOUT_SECONDS = 15

_VERSION = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:-main\.(\d+))?$")


@dataclass(frozen=True)
class NewerVersion:
    tag: str
    version: str


def reason_to_skip_the_check(
    installed_version: str, environment: Mapping[str, str]
) -> str | None:
    for variable in ("CI", "NO_UPDATE_NOTIFIER", "RIKTIG_NO_UPDATE_CHECK"):
        if environment.get(variable):
            return f"{variable} is set"
    if installed_version == "0.0.0":
        return "this is a build from source (version 0.0.0)"
    return None


def _parse(text: object) -> tuple[int, int, int, int | None] | None:
    match = _VERSION.match(text) if isinstance(text, str) else None
    if match is None:
        return None
    prerelease = int(match.group(4)) if match.group(4) is not None else None
    return int(match.group(1)), int(match.group(2)), int(match.group(3)), prerelease


def _is_newer(candidate_text: object, installed_text: str) -> bool:
    candidate = _parse(candidate_text)
    installed = _parse(installed_text)
    if candidate is None or installed is None:
        return False
    if candidate[:3] != installed[:3]:
        return candidate[:3] > installed[:3]
    if (candidate[3] is None) != (installed[3] is None):
        return installed[3] is not None
    return (candidate[3] or 0) > (installed[3] or 0)


def newer_version(
    installed_version: str, dist_tags: Mapping[str, object]
) -> NewerVersion | None:
    tags_to_compare = ["latest"]
    parsed = _parse(installed_version)
    if parsed is not None and parsed[3] is not None:
        tags_to_compare.append("next")
    newest = None
    for tag in tags_to_compare:
        version = dist_tags.get(tag)
        if not _is_newer(version, installed_version):
            continue
        if newest is not None and not _is_newer(version, newest.version):
            continue
        newest = NewerVersion(tag, str(version))
    return newest


def fetch_dist_tags(environment: Mapping[str, str]) -> Mapping[str, object]:
    """Asks the registry for the package's dist-tags, sending nothing but its name. Raises `OSError` or `ValueError`."""
    registry = (environment.get("npm_config_registry") or DEFAULT_REGISTRY).rstrip("/")
    url = f"{registry}/-/package/{PACKAGE_NAME}/dist-tags"
    with urllib.request.urlopen(url, timeout=REGISTRY_TIMEOUT_SECONDS) as response:  # noqa: S310
        dist_tags = json.loads(response.read().decode("utf-8"))
    if not isinstance(dist_tags, dict):
        raise ValueError("the registry answered no dist-tags")
    return dist_tags


FetchDistTags = Callable[[Mapping[str, str]], Mapping[str, object]]
