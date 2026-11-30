def first_even(numbers):
    for number in numbers:
        if number % 2 == 0:
            found = number
    return found


def evens(lists):
    results = []
    for numbers in lists:
        try:
            value = first_even(numbers)  # |first_even
        except UnboundLocalError:
            value = None
        results.append(value)
    return results


assert evens([[2], [1]]) == [2, None]
