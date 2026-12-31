#!/usr/bin/env python
# Copyright

# What a customer pays.
class Rounded(Exception):
    def __str__(self):  # |__str__
        return "2"


assert str(Rounded()) == "2"
