import sys

import registry
import plugin

sys.modules.pop("plugin")
import plugin as again  # |again

assert registry.names == ["loaded", "loaded"]
