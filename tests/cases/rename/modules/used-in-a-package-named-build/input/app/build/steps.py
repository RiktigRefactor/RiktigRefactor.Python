from app.core import compute
from ..core import compute as same


def go():
    return compute(1) + same(1)
