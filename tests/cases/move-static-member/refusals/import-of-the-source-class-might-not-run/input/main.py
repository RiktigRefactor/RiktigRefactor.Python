from typing import TYPE_CHECKING

import target

if TYPE_CHECKING:
    from lib import Source


def get():
    try:
        return Source.LIMIT
    except NameError:
        return "not imported"


assert get() == "not imported"
print(get())
