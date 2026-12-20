def combine(numbers):
    for number in numbers:
        print([(total := number if number < 2 else total + number)])  # [[(total := number if number < 2 else total + number)]]


combine([1, 2, 3])
