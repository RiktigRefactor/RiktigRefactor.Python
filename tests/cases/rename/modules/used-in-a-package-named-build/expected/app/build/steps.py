from app.core import calculate
from ..core import calculate as same


def go():
    return calculate(1) + same(1)
