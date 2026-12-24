import collections.abc
import typing  # |typing


def is_mapping(value):
    return isinstance(value, collections.abc.Mapping)


assert is_mapping({})
