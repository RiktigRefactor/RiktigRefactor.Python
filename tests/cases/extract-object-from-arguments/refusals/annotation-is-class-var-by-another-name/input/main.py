from typing import ClassVar as CV


def quote(sku, price: CV, qty=1):  # |quote
    return price * qty


assert quote("a", 2, 3) == 6
