"""Check the types with mypy, and that `mypy.ini` suppresses no kind of finding that its module no longer has."""

from __future__ import annotations

import configparser
import re
import subprocess
import sys
import tempfile
from pathlib import Path

CONFIGURATION = Path("mypy.ini")
SUPPRESSED_CODES = "disable_error_code"
FINDING = re.compile(
    r"^(?P<path>[^:]+\.py):\d+: error: .*\[(?P<code>[a-z-]+)\]$", re.MULTILINE
)


def main() -> int:
    findings = subprocess.run([sys.executable, "-m", "mypy"], check=False)
    if findings.returncode != 0:
        return findings.returncode
    stale = sorted(
        suppressions()
        - findings_without_suppressions()
        - ignore_comments_for_suppressed_findings()
    )
    for module, code in stale:
        print(
            f"{CONFIGURATION}: {module} has no finding of the kind {code} any more; delete its suppression."
        )
    return 1 if stale else 0


def suppressions() -> set[tuple[str, str]]:
    configuration = read_configuration()
    return {
        (section[len("mypy-") :], code.strip())
        for section in configuration.sections()
        if section.startswith("mypy-")
        for code in configuration.get(section, SUPPRESSED_CODES, fallback="").split(",")
        if code.strip()
    }


def ignore_comments_for_suppressed_findings() -> set[tuple[str, str]]:
    """mypy reports an ignore comment as unused when its finding is suppressed in `mypy.ini` too."""
    return {
        (module, "unused-ignore")
        for module, code in suppressions()
        if code != "unused-ignore"
    }


def findings_without_suppressions() -> set[tuple[str, str]]:
    configuration = read_configuration()
    for section in configuration.sections():
        configuration.remove_option(section, SUPPRESSED_CODES)
    with tempfile.TemporaryDirectory() as directory:
        without_suppressions = Path(directory, CONFIGURATION.name)
        with without_suppressions.open("w", encoding="utf-8") as file:
            configuration.write(file)
        checked = subprocess.run(
            [
                *(
                    sys.executable,
                    "-m",
                    "mypy",
                    "--config-file",
                    str(without_suppressions),
                ),
                *("--cache-dir", ".mypy_cache/without_suppressions"),
                *("--no-pretty", "--show-error-codes", "--no-color-output"),
            ],
            check=False,
            stdout=subprocess.PIPE,
            encoding="utf-8",
        )
    if checked.returncode not in (0, 1):
        sys.exit(checked.stdout)
    return {
        (module_name(finding["path"]), finding["code"])
        for finding in FINDING.finditer(checked.stdout)
    }


def module_name(path: str) -> str:
    parts = Path(path).with_suffix("").parts[1:]
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def read_configuration() -> configparser.RawConfigParser:
    configuration = configparser.RawConfigParser()
    configuration.read(CONFIGURATION, encoding="utf-8")
    return configuration


if __name__ == "__main__":
    sys.exit(main())
