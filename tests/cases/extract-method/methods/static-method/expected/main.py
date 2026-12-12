def doubled(value):
    return value * 2

class Numbers:
    @staticmethod
    def double_plus_one(value):
        return doubled(value) + 1


assert Numbers.double_plus_one(4) == 9
assert Numbers().double_plus_one(1) == 3
