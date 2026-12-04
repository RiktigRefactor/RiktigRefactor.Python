def running_totals(numbers):
    total = 0
    last = 0
    seen = []
    for number in numbers:
        seen.append(last)
        def _extracted1(total, number):
            total += number
            last = total
            return total, last
        total, last = _extracted1(total, number)
    return last, seen


assert running_totals([1, 2, 3]) == (6, [0, 1, 3])
print(running_totals([1, 2, 3]))
