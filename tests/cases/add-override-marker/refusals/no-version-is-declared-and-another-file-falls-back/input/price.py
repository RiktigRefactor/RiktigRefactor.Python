try:
    from typing import override
except ImportError:

    def override(method):
        return method


class Price:
    @override
    def __repr__(self):
        return "price"
