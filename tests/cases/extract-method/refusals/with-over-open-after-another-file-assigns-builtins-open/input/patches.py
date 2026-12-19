import builtins
import contextlib

builtins.open = lambda path: contextlib.suppress(KeyError)
