from pricing import __getattribute__ as get_from_pricing

try:
    get_from_pricing("doub" + "led")
    found = True
except AttributeError:
    found = False
assert not found
