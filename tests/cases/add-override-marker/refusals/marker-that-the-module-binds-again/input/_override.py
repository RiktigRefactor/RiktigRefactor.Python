try:
    from typing import override
except ImportError:

    def override(method):
        return method


override = staticmethod
