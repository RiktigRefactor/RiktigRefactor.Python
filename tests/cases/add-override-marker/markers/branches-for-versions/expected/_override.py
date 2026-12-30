import sys

if sys.version_info >= (3, 12):
    from typing import override
else:

    def override(method):
        return method
