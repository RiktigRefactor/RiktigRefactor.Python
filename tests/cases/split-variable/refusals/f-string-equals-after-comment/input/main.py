def f():
    amount = 1
    amount = 2  # |amount
    return f"""{amount  # a comment may come before the equals sign
    =}"""


assert f().startswith("amount")
