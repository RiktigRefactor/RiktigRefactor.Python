def price(amount):
    return amount * 2 + 1  # [amount * 2]


def test_price():
    assert price(1) == 3
