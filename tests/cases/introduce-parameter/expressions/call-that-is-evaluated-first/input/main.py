def next_number():
    numbers.append(len(numbers))
    return numbers[-1]


def label(kind):
    """The kind, with a number."""
    prefix = "no. "
    number = next_number()  # [next_number()]
    return kind + prefix + str(number)


numbers = []
assert [label("a"), label("b")] == ["ano. 0", "bno. 1"]
