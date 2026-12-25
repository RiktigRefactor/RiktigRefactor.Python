def name(n):
    if n == 1:
        text = "one"
    elif n == 2:
        text = "two"
    return text


def names(numbers):
    results = []
    for number in numbers:
        try:
            result = name(number)  # |name
        except UnboundLocalError:
            result = None
        results.append(result)
    return results


assert names([1, 3]) == ["one", None]
