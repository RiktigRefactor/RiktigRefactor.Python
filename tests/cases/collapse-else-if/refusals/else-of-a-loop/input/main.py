def first_even(numbers, default):
    for number in numbers:
        if number % 2 == 0:
            break
    else:  # |else
        if default:
            number = default
    return number


assert [first_even([1, 2], 5), first_even([1], 5), first_even([1], 0)] == [2, 5, 1]
