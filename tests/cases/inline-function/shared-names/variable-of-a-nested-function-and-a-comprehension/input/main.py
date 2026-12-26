def with_tax(amount):
    total = amount * 2
    return total


def invoice(amount):
    def shown(total):
        return f"{total}!"

    parts = [total for total in range(amount)]
    return shown(with_tax(len(parts)))


def twice(amount):
    doubled = with_tax(amount)  # |with_tax
    return [total + doubled for total in range(2)]


assert [invoice(3), twice(1)] == ["6!", [2, 3]]
