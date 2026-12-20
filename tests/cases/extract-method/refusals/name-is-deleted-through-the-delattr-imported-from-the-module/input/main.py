from pricing import __delattr__ as delete_from_pricing

try:
    delete_from_pricing("doub" + "led")
    deleted = True
except AttributeError:
    deleted = False
assert not deleted
