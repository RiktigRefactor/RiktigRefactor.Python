"""The Python that a workspace is checked against, and what only that Python can say about the workspace's code.

Every question about a version of Python that is about the checked code, not about the Python that runs the tool, belongs
here. Questions and answers are plain data, so that another process, run by that Python, can answer them later. For now
the running Python answers.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass

from riktigrefactor.python_version import RUNNING_VERSION


class DoesNotCompileError(Exception):
    """The attributes are those of `SyntaxError`."""

    def __init__(self, message: str, lineno: int | None, offset: int | None) -> None:
        super().__init__(message)
        self.lineno = lineno
        self.offset = offset


@dataclass(frozen=True)
class Target:
    version: tuple[int, int]

    def check_compiles(self, path: str, text: str) -> None:
        """Raises `DoesNotCompileError`, or `RecursionError`."""
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                compile(text, path, "exec", dont_inherit=True)
        except (SyntaxError, ValueError) as error:
            raise _does_not_compile(error) from error


RUNNING_PYTHON = Target(RUNNING_VERSION)


def _does_not_compile(error: SyntaxError | ValueError) -> DoesNotCompileError:
    return DoesNotCompileError(
        str(error), getattr(error, "lineno", None), getattr(error, "offset", None)
    )
