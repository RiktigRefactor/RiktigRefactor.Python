calls = []


def price(amount):
    calls.append(amount)
    return amount * 2 + 1  # [amount * 2]


def test_price():
    assert price(1) == 3
    assert calls == [1]
