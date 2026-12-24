from __future__ import annotations


def pair(a, b):  # |pair
    return a, b


def annotated(x: pair(1, 2)):
    return x


assert annotated.__annotations__ == {"x": "pair(1, 2)"}
