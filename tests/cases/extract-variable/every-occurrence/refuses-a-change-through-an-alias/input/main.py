def report(order):
    first = len(order["items"])  # [len(order["items"])]
    items = order["items"]
    items += [1]
    return first, len(order["items"])


assert report({"items": []}) == (0, 1)
