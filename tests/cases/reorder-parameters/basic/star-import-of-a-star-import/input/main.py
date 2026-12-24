import shop
from shop import subtract

assert subtract(5, 3) == 2
assert shop.subtract(5, b=3) == 2
