def evens(numbers):
    found = []
    for number in numbers:
        if number % 2 == 0 or number > 100:  # |if
            found.append(number)
    else:
        found.append(-1)
    return found


assert evens([1, 2, 3]) == [2, -1]
