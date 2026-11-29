def first_big(numbers):
    found = None
    for index in range(3):  # |for
        if numbers[index] > 10:
            found = numbers[index]
            break
    return found


assert first_big([1, 20, 30]) == 20
