__lazy_modules__ = ["pricing"]
import pricing
from order import Order

print("start")
print(Order.RATE)
print(pricing.Pricing.BASE)
assert Order.RATE == 3
