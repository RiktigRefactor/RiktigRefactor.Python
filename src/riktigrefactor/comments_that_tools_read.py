"""Comments that Python, or something that starts or compiles a program, reads, and those that other tools read.

docs/change-comment.md lists them for users, with a source for each; a test compares it with this file.
"""

from __future__ import annotations

import re

_SCRIPT_METADATA = re.compile(
    r"^# /// script\n(?:#(?: .*)?\n)+# ///$",
    re.MULTILINE,
)
_ENCODING_DECLARATION = re.compile(r"[ \t\f]*#.*?coding[:=][ \t]*[-\w.]+", re.ASCII)
_BLANK_OR_COMMENT = re.compile(r"[ \t\f]*(?:#.*)?")
_COMPILER_DIRECTIVE = re.compile(
    r"[ \t\f]*#\s*(?:(?:cython|distutils|nuitka-project[-\w]*)\s*:|pythran\s+export\b)"
)

DOCUMENTATION_COMMENT = "#:"
TOOLS_THAT_READ = {
    "a linter": re.compile(
        r"#\s*(?:[nN][oO][qQ][aA]\b|(?:pylint|flake8|ruff)\s*:|lint-(?:ignore|fixme)\b)"
    ),
    "a type checker": re.compile(
        r"#\s*(?:type:\s*\S|(?:mypy|pyright|pytype)\s*:|(?:ty|pyrefly):\s*ignore\b|pyre-(?:ignore|fixme|strict|unsafe)\b)"
    ),
    "a tool that reads pragmas": re.compile(r"#\s*(?:pragma|PRAGMA)\b"),
    "a formatter": re.compile(
        r"#\s*(?:fmt:\s*(?:on|off|skip)\b|(?:yapf|isort)\s*:|autopep8:\s*(?:on|off)\b)"
    ),
    "a security scanner": re.compile(r"#\s*(?:nosec\b|nosemgrep\b)|\bNOSONAR\b"),
    "a spelling checker": re.compile(
        r"#\s*(?:(?:cspell|spell-checker)\s*:|codespell:ignore\b)"
    ),
    "a documentation tool": re.compile(
        r"#\s*(?:begin-snippet\b|end-snippet\b|\[(?:START|END) )|^#:"
    ),
    "a translation tool": re.compile(r"#\s*Translators:"),
    "a license scanner": re.compile(r"#\s*SPDX-[A-Z]"),
    "a build tool": re.compile(r"#\s*gazelle:"),
    "an editor": re.compile(
        r"#\s*(?:noinspection\b|endregion\b|vim?:\s*(?:set?\b|\w+=)|-\*-.*-\*-)|#region\b|^#\s?%%"
    ),
}
"""Each pattern finds its tool's comments anywhere in a comment, as in `# why  # noqa`."""


def tool_that_reads(comment_line: str) -> str | None:
    for tool, pattern in TOOLS_THAT_READ.items():
        if pattern.search(comment_line):
            return tool
    return None


def comments_that_python_reads(lines: list[str]) -> dict[tuple[int, int], str]:
    """The text of each, by its first and last line (1-based); an encoding declaration must also stay on its line."""
    found = {}
    if lines[0].startswith("#!"):
        found[1, 1] = lines[0]
    for index, line in enumerate(lines[:2]):
        if _ENCODING_DECLARATION.match(line):
            found[index + 1, index + 1] = f"line {index + 1}: {line}"
            break
        if not _BLANK_OR_COMMENT.fullmatch(line):
            break
    text = "\n".join(lines)
    for block in _SCRIPT_METADATA.finditer(text):
        first = text.count("\n", 0, block.start()) + 1
        found[first, first + block.group().count("\n")] = block.group()
    for number, line in enumerate(lines, start=1):
        if _COMPILER_DIRECTIVE.match(line):
            found[number, number] = line
    return found
