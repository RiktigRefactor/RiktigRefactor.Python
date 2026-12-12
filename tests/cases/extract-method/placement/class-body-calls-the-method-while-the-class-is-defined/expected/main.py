def scaled(value, factor):
    return value * factor

class Table:
    def scale(value, factor):
        return scaled(value, factor) + 0

    DOZEN = scale(3, 4)


assert Table.DOZEN == 12
