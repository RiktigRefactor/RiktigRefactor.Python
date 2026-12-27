from typing import List


def cost(order) -> int:
    return order[1]


orders: List[tuple] = [("a", 2), ("b", 1)]
assert sorted(orders, key=cost)[0] == ("b", 1)
