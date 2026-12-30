try:
    from typing import override
except ImportError:
    override = staticmethod
