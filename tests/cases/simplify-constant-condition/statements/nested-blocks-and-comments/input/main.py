def total(numbers):
    result = 0
    if "on":  # |if
        # every number counts
        for number in numbers:
            if number > 0:
                result += number  # positive only

            else:
                result -= 0
        # done adding
    return result


assert total([1, -2, 3]) == 4
