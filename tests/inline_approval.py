"""Inline approvals: the approved text of a test is its docstring."""

import inspect
import sys
import textwrap

if sys.version_info >= (3, 8):
    from approvaltests import Options, verify


def verify_inline(received: str) -> None:
    if sys.version_info < (3, 8):
        # The last ApprovalTests for Python 3.7 has no inline approvals.
        assert received.rstrip("\n") == _docstring_of_the_running_test()
    else:
        verify(received, options=Options().inline())


def _docstring_of_the_running_test() -> str:
    code = next(
        frame.frame.f_code
        for frame in inspect.stack()
        if frame.function.startswith("test_")
    )
    return textwrap.dedent(code.co_consts[0]).strip("\n")


def with_the_error_wording_of_the_latest_python(text: str) -> str:
    """Before Python 3.15, the compiler says "argument" where it now says "parameter"."""
    return text.replace("duplicate argument", "duplicate parameter")
