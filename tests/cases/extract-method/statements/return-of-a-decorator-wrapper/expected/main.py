import functools
import pickle


def extracted(function, calls):
    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        calls.append(args)
        return function(*args, **kwargs), len(calls)

    return wrapper

def counted(function):
    calls = []
    return extracted(function, calls)


@counted
def double(number):
    return number * 2


@counted
def negate(number):
    return -number


assert double(3) == (6, 1)
assert double(number=4) == (8, 2)
assert negate(1) == (-1, 1)
assert double.__qualname__ == "double"
assert pickle.loads(pickle.dumps(double)) is double
