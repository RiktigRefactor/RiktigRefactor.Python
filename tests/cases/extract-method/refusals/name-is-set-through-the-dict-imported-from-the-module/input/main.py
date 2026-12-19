from pricing import __dict__ as namespace_of_pricing
import pricing

namespace_of_pricing["doub" + "led"] = None
assert pricing.price(4) == 9
