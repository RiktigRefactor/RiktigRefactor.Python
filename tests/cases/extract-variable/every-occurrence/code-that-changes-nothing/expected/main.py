class Order:
    def __init__(self, total):
        self.total = total


def update(order, tell):
    count = order.total
    before = count
    names = []
    for number in range(3):
        if len(names) < 2:
            names.append(order)
    print("updated", len(names))
    tell(count)


seen = []
update(Order(5), seen.append)
assert seen == [5]
