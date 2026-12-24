def differences(numbers):
    def subtract(b, a):
        return a - b

    return [subtract(1, number) for number in numbers], (lambda: subtract(3, 5))()


assert differences([1, 2]) == ([0, 1], 2)
