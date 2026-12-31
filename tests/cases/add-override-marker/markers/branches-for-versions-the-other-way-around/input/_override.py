import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing_extensions import override
elif sys.version_info < (3, 12):

    def override(method, /):
        return method

else:
    from typing import override
