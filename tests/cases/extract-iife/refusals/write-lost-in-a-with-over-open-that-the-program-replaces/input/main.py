import builtins
import contextlib

builtins.open = lambda path: contextlib.suppress(ValueError)


def run():
    seen = 0
    with open(__file__):
        # [
        seen = 1
        raise ValueError
        # ]
    return seen


assert run() == 1
