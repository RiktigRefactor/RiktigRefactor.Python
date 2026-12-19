from contextlib import suppress


def fail():
    raise ValueError


def value_or(default):
    with suppress(ValueError), fail() as value:
        pass
    return default or value  # [default or value]


print(value_or(1))
assert value_or(1) == 1
