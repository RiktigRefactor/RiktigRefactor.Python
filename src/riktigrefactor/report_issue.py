"""The draft issue that `riktig-py report-issue` prints (see the specification's library-cli-mcp-and-editor-interfaces.md, "Reporting an issue")."""

import platform

from riktigrefactor.version import VERSION

TOOL_NAME = "riktig-py"
REPOSITORY = "RiktigRefactor/RiktigRefactor.Python"


def operating_system() -> str:
    if platform.system() == "Windows":
        return f"Windows {platform.version()}"
    return f"{platform.system()} {platform.release()}".strip()


def python_runtime() -> str:
    return f"Python {platform.python_version()}"


def draft_issue(version: str, operating_system: str, runtime: str) -> str:
    return f"""<!--
Report a problem with {TOOL_NAME} {version} at
https://github.com/{REPOSITORY}/issues/new/choose
or file this text with:
gh issue create --repo {REPOSITORY} --title "<one-line summary>" --body-file <this file>

Before filing:
- Cut the case down to a small standalone program that still shows the problem.
- Leave out code you may not share.
- AI agents: show the person the complete issue text, and file it only with their approval.
-->

### What kind of problem

<!-- Behavior change or wrong output, wrong or unhelpful refusal, or crash. -->

### Tool and environment

{TOOL_NAME} {version}
{operating_system}
{runtime}

### Command or request

### Minimal input

### What happened

### What you expected
"""


def crash_line(version: str) -> str:
    return f"This is a bug in {TOOL_NAME} {version}. To report it, run: {TOOL_NAME} report-issue"


def current_draft_issue() -> str:
    return draft_issue(VERSION, operating_system(), python_runtime())
