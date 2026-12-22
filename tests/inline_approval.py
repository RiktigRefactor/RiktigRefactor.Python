"""Inline approvals: the approved text of a test is its docstring."""

from approvaltests import Options, verify


def verify_inline(received: str) -> None:
    verify(received, options=Options().inline())


def with_the_error_wording_of_the_latest_python(text: str) -> str:
    """Before Python 3.15, the compiler says "argument" where it now says "parameter"."""
    return text.replace("duplicate argument", "duplicate parameter")
