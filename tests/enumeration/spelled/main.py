import contextlib
import cProfile
import importlib.util
import io
import pkgutil
import timeit
from unittest import mock

import parts
from parts import double

PROFILED = "parts.work(amount=3)"


def load(name):
    spec = importlib.util.find_spec(name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def discounted(order, percent):
    rate = 1 - percent / 100
    return order.total(factor=rate)


with mock.patch.multiple(parts, describe=lambda prefix: prefix + " patched"):
    print(parts.describe("first"))
print(parts.describe("second"))
with contextlib.redirect_stdout(io.StringIO()):
    cProfile.run(PROFILED)
timeit.timeit("parts.work(4)", "import parts", number=2)
print(parts.calls)
scope = {"double": double}
exec("answer = double(number=4)", scope)
print(scope["answer"], pkgutil.resolve_name("parts:double")(number=3, times=2))
plugin = load("hello")
print(plugin.run(times=2), plugin.Plugin(label="plugin").label)
print(discounted(parts.Order([1, 2]), percent=50))
