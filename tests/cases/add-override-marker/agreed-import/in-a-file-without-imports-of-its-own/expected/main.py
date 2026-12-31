from shop import Rounded

import shop.price

assert Rounded().total() == 2 and repr(shop.price.Price()) == "price"
