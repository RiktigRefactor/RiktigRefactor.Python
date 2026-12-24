def join(a, b):  # |join
    return a, b


def call(order):
    return join(order["price"], order["qty"])


assert call({"price": 1, "qty": 2}) == (1, 2)
try:
    call({})
except KeyError as error:
    assert error.args == ("price",)
else:
    raise AssertionError
