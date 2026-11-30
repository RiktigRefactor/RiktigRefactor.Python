import pricing
from shop import total, keep

assert total([1]) == keep() == pricing.unrelated() - 1
