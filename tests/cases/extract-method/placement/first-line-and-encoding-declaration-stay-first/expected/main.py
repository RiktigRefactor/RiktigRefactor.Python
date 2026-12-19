#!/usr/bin/env python3
# -*- coding: utf-8 -*-
def doubled(amount):
    return amount * 2

# Prices are in cents.
def price(amount):
    return doubled(amount) + 1


assert price(4) == 9
with open(__file__, encoding="utf-8") as source:
    assert source.readline().startswith("#!")
    assert "coding" in source.readline()
