class Numbers:
    @staticmethod
    def double_plus_one(value):
        return value * 2 + 1  # [value * 2]


assert Numbers.double_plus_one(4) == 9
assert Numbers().double_plus_one(1) == 3
