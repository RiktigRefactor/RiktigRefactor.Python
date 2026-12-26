import typing

import hints


def check(value):  # |check
    return value + 1


def user(value: hints.HINT = 1):
    return value


assert typing.get_type_hints(user)["value"] is check
