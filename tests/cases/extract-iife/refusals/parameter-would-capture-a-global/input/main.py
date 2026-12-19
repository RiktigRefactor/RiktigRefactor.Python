x = 5


class Totals:
    x = 1
    y = x + sum(x for _ in range(2))  # [x + sum(x for _ in range(2))]


print(Totals.y)
assert Totals.y == 11
