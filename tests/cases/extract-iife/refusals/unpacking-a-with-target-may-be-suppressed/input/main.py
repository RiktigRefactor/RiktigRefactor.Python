from contextlib import contextmanager


@contextmanager
def not_a_pair():
    try:
        yield 5
    except TypeError:
        pass


def first_or(default):
    with not_a_pair() as (first, second):
        pass
    return default or first  # [default or first]


print(first_or(1))
assert first_or(1) == 1
