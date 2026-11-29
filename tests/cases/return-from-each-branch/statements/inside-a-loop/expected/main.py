def first_label(numbers):
    for number in numbers:
        if number:
            return "nonzero"
        else:
            return "zero"
    return "empty"


assert first_label([0, 1]) == "zero"
assert first_label([1]) == "nonzero"
assert first_label([]) == "empty"
