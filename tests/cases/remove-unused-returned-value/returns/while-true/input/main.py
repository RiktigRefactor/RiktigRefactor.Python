def first_even(numbers):
    position = 0
    while True:
        if numbers[position] % 2 == 0:
            return position, numbers[position]  # |position
        position += 1


def even(numbers):
    position, number = first_even(numbers)
    return number


assert even([3, 5, 6]) == 6
