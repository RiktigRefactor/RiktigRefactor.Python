def running_total(numbers):
    for index, number in enumerate(numbers):
        # [
        if index == 0:
            total = 0
        total += number
        print(total)
        # ]


running_total([1, 2, 3])
