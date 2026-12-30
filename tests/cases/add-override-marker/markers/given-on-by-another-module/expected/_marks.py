from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing_extensions import override as is_override
else:

    def is_override(method):
        return method
