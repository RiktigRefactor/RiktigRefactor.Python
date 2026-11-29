def first_label(numbers):
    for number in numbers:
        if number:
            label = "nonzero"
        else:
            label = "zero"
        return label  # |label
    return "empty"


assert first_label([0, 1]) == "zero"
assert first_label([1]) == "nonzero"
assert first_label([]) == "empty"
