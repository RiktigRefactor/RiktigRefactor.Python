def differences(numbers):
    def subtract(a, b):  # |subtract
        return a - b

    return [subtract(number, 1) for number in numbers], (lambda: subtract(5, 3))()


assert differences([1, 2]) == ([0, 1], 2)
