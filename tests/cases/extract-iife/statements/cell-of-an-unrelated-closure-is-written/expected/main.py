def make():
    count = 1
    return lambda: count


def total(price):
    def _extracted1(price):
        tax = price * 2
        return tax
    tax = _extracted1(price)
    return price + tax


function = make()
function.__closure__[0].cell_contents = 2
assert function() == 2
assert total(1) == 3
