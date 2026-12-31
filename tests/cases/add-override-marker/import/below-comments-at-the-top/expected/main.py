#!/usr/bin/env python
# Copyright

from typing import override


# What a customer pays.
class Rounded(Exception):
    @override
    def __str__(self):
        return "2"


assert str(Rounded()) == "2"
