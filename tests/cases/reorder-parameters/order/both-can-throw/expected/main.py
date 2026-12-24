def join(b, a):
    return a, b


def call(order):
    return join(a=order["price"], b=order["qty"])


assert call({"price": 1, "qty": 2}) == (1, 2)
try:
    call({})
except KeyError as error:
    assert error.args == ("price",)
else:
    raise AssertionError
