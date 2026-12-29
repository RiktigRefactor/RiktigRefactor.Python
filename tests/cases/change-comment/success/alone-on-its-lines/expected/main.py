def widest(rows):
    # Ties keep their order.

    # sort rows by length
    ordered = sorted(rows, key=len)
    return ordered[-1]  # last one


assert widest(["a", "abc", "ab"]) == "abc"
