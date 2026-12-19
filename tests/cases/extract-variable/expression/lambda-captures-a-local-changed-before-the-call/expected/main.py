def total_after_adding(amount):
    total = 1

    def add():
        nonlocal total
        total += amount
        return 0

    get_total = lambda: total
    return add() + (get_total)()


assert total_after_adding(5) == 6
