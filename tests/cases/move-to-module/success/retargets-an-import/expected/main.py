import pricing
from shop import keep
from pricing import total

assert total([1]) == keep() == pricing.unrelated() - 1
