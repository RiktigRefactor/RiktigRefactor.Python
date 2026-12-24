def join(b, a):
    return a, b


def call(order):
    return join(2, order["price"])


assert call({"price": 1}) == (1, 2)
try:
    call({})
except KeyError as error:
    assert error.args == ("price",)
else:
    raise AssertionError
