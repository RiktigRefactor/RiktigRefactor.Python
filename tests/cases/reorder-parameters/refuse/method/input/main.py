class Calculator:
    def subtract(self, a, b):  # |subtract
        return a - b


class Reversed:
    def subtract(self, a, b):
        return b - a


assert [each.subtract(5, 3) for each in (Calculator(), Reversed())] == [2, -2]
