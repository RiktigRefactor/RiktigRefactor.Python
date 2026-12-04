class Target:
    OTHER = 1


class Source:
    UNITS = 2

    @staticmethod
    def factorial(number):  # |factorial
        return 1 if number < 2 else number * Source.factorial(number - 1) * Source.UNITS // 2


assert Source.factorial(5) == 120
print(Source.factorial(5))
