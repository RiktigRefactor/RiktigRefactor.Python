def test_doubling(amount):
    return amount * 2

def price(amount):
    return test_doubling(amount) + 1


def test_price():
    assert price(1) == 3
