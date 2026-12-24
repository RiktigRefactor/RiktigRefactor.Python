__all__ = ["price"]
__all__ += []


def _doubled(amount):
    return amount * 2

def price(amount):
    return _doubled(amount) + 1
