from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing_extensions import override as override


def marker():
    from typing import override as own

    return own
