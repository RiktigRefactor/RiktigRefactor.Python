import cProfile
import contextlib
import io

calls = []


def work():  # |work
    calls.append(1)


CODE = "work()"
with contextlib.redirect_stdout(io.StringIO()):
    cProfile.run(CODE)
assert calls == [1]
