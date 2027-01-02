import os

__spec__.submodule_search_locations.append(
    os.path.join(os.path.dirname(__file__), os.pardir, "plugins")
)


def price(amount):
    return amount * 2 + 1  # [amount * 2]
