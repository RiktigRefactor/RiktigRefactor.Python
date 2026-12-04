def divide(numbers):
    attempts = 0
    for number in numbers:
        try:
            # [
            attempts += 1
            print(attempts, 6 // number)
            # ]
        except ZeroDivisionError:
            print("division by zero")


divide([1, 0, 3])
