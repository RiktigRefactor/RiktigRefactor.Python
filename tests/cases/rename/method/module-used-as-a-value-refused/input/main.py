import os

from shop import Order

system = os
assert system.sep in "/\\"
assert Order().label() == 3
