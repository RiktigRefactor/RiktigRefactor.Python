trace = []


def cost(item):
    trace.append(item)
    return item * 2


def total_of(items):
    total = 0
    for item in items:
        item_cost = cost(item)
        total += item_cost
    return total


assert total_of([1, 2, 3]) == 12
assert trace == [1, 2, 3]
