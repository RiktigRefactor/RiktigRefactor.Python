#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Prices are in cents.
def price(amount):
    return amount * 2 + 1  # [amount * 2]


assert price(4) == 9
with open(__file__, encoding="utf-8") as source:
    assert source.readline().startswith("#!")
    assert "coding" in source.readline()
