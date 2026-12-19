import pricing

assert pricing.price(4) == 9
assert getattr(pricing, "doubled", None) is None
