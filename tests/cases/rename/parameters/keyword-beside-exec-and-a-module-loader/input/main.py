import importlib.util


def discounted(price, percent):  # |percent
    return price - price * percent // 100


spec = importlib.util.find_spec("hello")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
scope = {}
exec("answer = 4", scope)
assert discounted(200, percent=50) == 100
