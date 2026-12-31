from shop.rounded import Rounded

assert Rounded().total() == 2

import shop

assert not hasattr(shop, "_override")
