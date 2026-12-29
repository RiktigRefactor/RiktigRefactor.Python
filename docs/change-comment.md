# Change Comment and Remove Comment

Replaces a comment with another one, or deletes it, and proves that the program stays the same.
The range is exactly [one whole comment](#one-whole-comment).
The tool makes no claim that the new text is true, or that the old comment was not needed.
Both are [experimental](command-line.md#experimental-refactorings).
See the [specification's page](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/refactorings/change-comment.md).

## Before

```python
def widest(rows):
    # get the rows
    # and sort them

    # sort rows by length
    ordered = sorted(rows, key=len)
    return ordered[-1]  # last one
```

## After

Change Comment of the first comment to `# Ties keep their order.`, and Remove Comment of the other two:

```python
def widest(rows):
    # Ties keep their order.

    ordered = sorted(rows, key=len)
    return ordered[-1]
```

## One whole comment

- All comments on consecutive lines that start in the same column are one comment, where only the first may have code before it.
  So comments after code on consecutive lines are separate.
- A comment that [Python](#comments-that-python-reads) or [another tool](#comments-that-other-tools-read) reads is a comment of its own, so `# noqa` between two other lines makes three comments.
- Lines that start with `#:`, which Sphinx reads as documentation, are one comment together, but not with ordinary ones.

A docstring is not a comment.
A range that covers less or more is refused (`not-one-whole-comment`), and the refusal shows the whole comment at its start.
To drop only some lines, use Change Comment with all of it, and give the lines that stay.

## Layout

Change Comment puts the new text where the old comment was.
Its further lines lose the indentation that they have in common, and start in the column of the comment.
Line breaks become those of the file.

Remove Comment deletes a comment after code with the whitespace before it, and one alone on its lines with those lines.
Of the blank lines before and after it, only the larger group stays, and none at the start or the end of the file.

## Why it preserves behavior

The tokens other than comments, with line ends and indentation, and the syntax tree must be the same before and after, or the refactoring refuses (`code-would-change`).
What Python and those who start or compile the program read in comments must be the same too.
A program that reads its own source, or depends on line numbers, can notice the edit ([limitations](limitations.md#what-a-program-can-observe-about-itself)).

## Comments that Python reads

An edit is refused (`comment-read-by-language`) when the old or the new comment is one of these, or when it moves another one into or out of its place.
An encoding declaration in effect must stay on its line.

| Comment | Where | Source |
|---|---|---|
| `#!/usr/bin/env python3` | The first line | [Python on Unix](https://docs.python.org/3/using/unix.html#miscellaneous) |
| `# -*- coding: utf-8 -*-` | The first line, or the second below a comment or a blank line | [Encoding declarations](https://docs.python.org/3/reference/lexical_analysis.html#encoding-declarations) |
| `# /// script` to `# ///` | Anywhere, not indented | [Inline script metadata](https://packaging.python.org/en/latest/specifications/inline-script-metadata/) |
| `# cython: boundscheck=False`, `# distutils: language=c++` | Anywhere, alone on the line | [Cython](https://cython.readthedocs.io/en/latest/src/userguide/source_files_and_compilation.html) |
| `# nuitka-project: --mode=onefile` | Anywhere, alone on the line | [Nuitka](https://nuitka.net/user-documentation/user-manual.html) |
| `# pythran export total(int)` | Anywhere, alone on the line | [Pythran](https://pythran.readthedocs.io/en/latest/MANUAL.html) |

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

## What is refused

See [refusal-codes.md](../refusal-codes.md) for the codes.

- The range is not exactly one whole comment (`not-one-whole-comment`).
- The new text is empty, has a line that is no comment, or would not be one whole comment in the file, for example because it would join a comment beside it (`new-text-not-one-comment`).
- The comment has the new text already (`comment-unchanged`).
- The old or the new comment is one that [Python reads](#comments-that-python-reads) (`comment-read-by-language`).
- The comment is in a t-string, or in an f-string that has `=` anywhere in its fields (`comment-text-recorded`).
  Such a string can record the source text around the comment, and Python 3.12 and 3.13 leave comments out of it, so the syntax tree would not show every difference.
- Python would read other code, such as after a backslash at the end of the line before the comment (`code-would-change`).

## Commit message

The [suggested message](command-line.md) starts with `. c`, for a change of comments only.
It names the function or class directly below the comment, in the same column, or else the innermost one around it, or else the file.

## Command

```shell
riktig-py change-comment --experimental --workspace . --file src/rows.py --selection-pattern '(# get the rows\n    # and sort them)' --new-text '# Ties keep their order.'
riktig-py remove-comment --experimental --workspace . --file src/rows.py --selection-pattern '(# last one)'
```

`--new-text -` reads the new comment from stdin, as UTF-8, since not every shell can give an argument of several lines.
