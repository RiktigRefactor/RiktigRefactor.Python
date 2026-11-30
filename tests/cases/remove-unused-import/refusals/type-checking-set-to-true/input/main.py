import typing

import registry

typing.TYPE_CHECKING = True

if typing.TYPE_CHECKING:
    import plugin  # |plugin

assert registry.names == ["loaded"]
