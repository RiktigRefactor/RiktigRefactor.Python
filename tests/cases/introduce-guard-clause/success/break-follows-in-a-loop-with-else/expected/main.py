def first_run(numbers):
    found = []
    for number in numbers:
        if not number > 0:
            break
        found.append(number)
        if number < 10:
            continue
        break
    else:
        found.append("all")
    return found


assert first_run([1, 2, 0, 3]) == [1, 2]
assert first_run([1, 2]) == [1, 2, "all"]
assert first_run([20]) == [20]
