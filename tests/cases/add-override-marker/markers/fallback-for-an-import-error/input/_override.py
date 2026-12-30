try:
    from typing import override
except ImportError:

    def override(method):
        """Do nothing before Python 3.12."""
        return method
