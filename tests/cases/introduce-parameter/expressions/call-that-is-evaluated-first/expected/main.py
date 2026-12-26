def next_number():
    numbers.append(len(numbers))
    return numbers[-1]


def label(kind, new_number):
    """The kind, with a number."""
    prefix = "no. "
    number = new_number
    return kind + prefix + str(number)


numbers = []
assert [label("a", next_number()), label("b", next_number())] == ["ano. 0", "bno. 1"]
