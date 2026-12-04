__lazy_modules__ = ["order"]
import pricing
from order import Order

print("start")
print(Order.RATE)
assert Order.RATE == 3
