def f():
    amount = 1
    amount = 2  # |amount
    return f"{amount=}"


assert f() == "amount=2"
