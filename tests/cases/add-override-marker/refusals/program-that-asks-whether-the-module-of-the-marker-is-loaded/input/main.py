from shop.rounded import Rounded

assert Rounded().total() == 2

import sys

assert "shop._override" not in sys.modules
