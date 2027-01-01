# Change Comment and Remove Comment

Replaces or deletes a comment, and proves that the program stays the same.
It makes no claim that the new text is true, or that the old comment was not needed.

## One whole comment

The range is exactly one whole comment, else the refusal shows it.

- Comments on consecutive lines in the same column are one comment, where only the first may have code before it.
- A comment that Python or a tool reads (below) is a comment of its own.
- `#:` lines are one comment together.

A docstring is not a comment.
To drop some lines, change the whole comment to the lines that stay.
`--new-text -` reads the new text from stdin.
Removing a comment also removes the space before it, or its lines, and surplus blank lines.

## Why it preserves behavior

The other tokens and the syntax tree must be the same before and after.
A program that reads its own source or line numbers can [notice](limitations.md#what-a-program-can-observe-about-itself).

## Comments that Python reads

An edit is refused when the old or new comment is one of these, or when it moves one into or out of place.

| Comment | Where |
|---|---|
| `#!/usr/bin/env python3` | The first line |
| `# -*- coding: utf-8 -*-` | The first line, or the second below a comment or blank line |
| `# /// script` to `# ///` | Anywhere, not indented |
| `# cython: boundscheck=False`, `# distutils: language=c++` | Anywhere, alone on the line |
| `# nuitka-project: --mode=onefile` | Anywhere, alone on the line |
| `# pythran export total(int)` | Anywhere, alone on the line |

## Comments that other tools read

The program is the same without them, so the refactoring goes on, with the warning `tool-may-read-comment` when the old or the new comment looks like one of these.
They are found anywhere in a comment, as in `# why  # noqa`, except `#:` and `# %%`, which are at its start.
The tool does not know every such comment, so having no warning proves nothing.

| Comment | Read by | Source |
|---|---|---|
| `# noqa: F401` | a linter | [Flake8](https://flake8.pycqa.org/en/latest/user/violations.html) |
| `# flake8: noqa` | a linter | [Flake8](https://flake8.pycqa.org/en/latest/user/violations.html) |
| `# pylint: disable=unused-import` | a linter | [Pylint](https://pylint.readthedocs.io/en/stable/user_guide/messages/message_control.html) |
| `# ruff: noqa` | a linter | [Ruff](https://docs.astral.sh/ruff/linter/) |
| `# lint-ignore: NoInheritFromObject` | a linter | [Fixit](https://fixit.readthedocs.io/en/latest/) |
| `# type: ignore` | a type checker | [mypy](https://mypy.readthedocs.io/en/stable/error_codes.html) |
| `# type: (int) -> str` | a type checker | [PEP 484](https://peps.python.org/pep-0484/#type-comments) |
| `# mypy: disallow-any-generics` | a type checker | [mypy](https://mypy.readthedocs.io/en/stable/inline_config.html) |
| `# pyright: basic` | a type checker | [Pyright](https://microsoft.github.io/pyright/#/comments) |
| `# pytype: disable=attribute-error` | a type checker | [pytype](https://google.github.io/pytype/user_guide.html) |
| `# ty: ignore` | a type checker | [ty](https://docs.astral.sh/ty/suppression/) |
| `# pyrefly: ignore` | a type checker | [Pyrefly](https://pyrefly.org/en/docs/error-suppressions/) |
| `# pyre-fixme[7]` | a type checker | [Pyre](https://pyre-check.org/docs/errors/) |
| `# pragma: no cover` | a tool that reads pragmas | [Coverage.py](https://coverage.readthedocs.io/en/latest/excluding.html) |
| `# pragma: no branch` | a tool that reads pragmas | [Coverage.py](https://coverage.readthedocs.io/en/latest/excluding.html) |
| `# pragma: allowlist secret` | a tool that reads pragmas | [detect-secrets](https://pypi.org/project/detect-secrets/) |
| `# fmt: off` | a formatter | [Black](https://black.readthedocs.io/en/stable/usage_and_configuration/the_basics.html) |
| `# yapf: disable` | a formatter | [YAPF](https://pypi.org/project/yapf/) |
| `# isort: skip` | a formatter | [isort](https://pypi.org/project/isort/) |
| `# autopep8: off` | a formatter | [autopep8](https://pypi.org/project/autopep8/) |
| `# nosec B602` | a security scanner | [Bandit](https://bandit.readthedocs.io/en/latest/config.html) |
| `# nosemgrep` | a security scanner | [Semgrep](https://semgrep.dev/docs/ignoring-files-folders-code) |
| `# NOSONAR` | a security scanner | [SonarQube](https://docs.sonarsource.com/sonarqube-server/latest/analyzing-source-code/languages/python/) |
| `# cspell:ignore riktig` | a spelling checker | [CSpell](https://cspell.org/docs/Configuration/document-settings) |
| `# codespell:ignore` | a spelling checker | [codespell](https://pypi.org/project/codespell/) |
| `#: The total in cm.` | a documentation tool | [Sphinx](https://www.sphinx-doc.org/en/master/usage/extensions/autodoc.html) |
| `# begin-snippet: total` | a documentation tool | [MarkdownSnippets](https://www.nuget.org/packages/MarkdownSnippets.Tool) |
| `# end-snippet` | a documentation tool | [MarkdownSnippets](https://www.nuget.org/packages/MarkdownSnippets.Tool) |
| `# [START total]` | a documentation tool | [snippet-bot](https://github.com/googleapis/repo-automation-bots/tree/main/packages/snippet-bot) |
| `# Translators: a greeting` | a translation tool | [Django](https://docs.djangoproject.com/en/stable/topics/i18n/translation/) |
| `# SPDX-License-Identifier: MIT` | a license scanner | [SPDX](https://spdx.dev/learn/handling-license-info/) |
| `# gazelle:ignore total` | a build tool | [Gazelle](https://github.com/bazel-contrib/rules_python/blob/main/gazelle/docs/directives.md) |
| `# noinspection PyUnresolvedReferences` | an editor | [PyCharm](https://www.jetbrains.com/help/pycharm/disabling-and-enabling-inspections.html) |
| `#region Totals` | an editor | [Visual Studio Code](https://code.visualstudio.com/docs/editing/codebasics) |
| `# %% Totals` | an editor | [Visual Studio Code](https://code.visualstudio.com/docs/python/jupyter-support-py) |
| `# vim: set ts=4` | an editor | [Vim](https://vimhelp.org/options.txt.html) |
| `# -*- mode: python -*-` | an editor | [Emacs](https://www.gnu.org/software/emacs/manual/html_node/emacs/Specifying-File-Variables.html) |

`# region` with a space is not recognized, since it is often the start of a sentence.

## Also refused

- An empty or multi-comment new text, or one that would join a neighbor, or is the same as the old.
- A comment in a t-string, or in an f-string with `=`, which can record source text.
- Python would read other code, such as after a backslash on the line above.

The [commit message](command-line.md) starts with `. c`, and names the declaration below or around the comment, or the file.
