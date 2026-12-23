def check(price):
    limit = 5
    # [
    raise ValueError("no")
    print(limit)
    # ]


try:
    check(1)
    raise AssertionError("no error")
except ValueError as error:
    assert error.args == ("no",)
