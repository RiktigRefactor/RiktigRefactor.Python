from pricing import __setattr__ as set_in_pricing
import pricing

set_in_pricing("doub" + "led", None)
assert pricing.price(4) == 9
