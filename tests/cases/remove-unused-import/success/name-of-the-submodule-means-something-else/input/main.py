from shop.pricing import RATE  # |RATE


class Order:
    pricing = "fixed"


assert hasattr(Order, "pricing")
assert {"pricing": 1}["pricing"] == 1
