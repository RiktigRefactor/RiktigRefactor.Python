class Target:
    OTHER = 1

    @staticmethod
    def factorial(number):
        return 1 if number < 2 else number * Target.factorial(number - 1) * Source.UNITS // 2


class Source:
    UNITS = 2


assert Target.factorial(5) == 120
print(Target.factorial(5))
