"""Inline approvals: the approved text of a test is its docstring."""

from approvaltests import Options, verify


def verify_inline(received: str) -> None:
    verify(received, options=Options().inline())
