def total(number):
    amount = 10
    if number > 9:
        amount = 1
    else:
        amount += number
    return amount  # |amount


assert total(10) == 1
assert total(1) == 11
