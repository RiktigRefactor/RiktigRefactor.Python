import pricing


def install(module):
    module.doubled = None


assert pricing.price(4) == 9
install(pricing)
assert pricing.price(4) == 9
