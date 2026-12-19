from pricing import __version__
import pricing

assert __version__ == "1.0"
assert pricing.price(4) == 9
