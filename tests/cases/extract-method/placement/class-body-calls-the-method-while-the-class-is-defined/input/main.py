class Table:
    def scale(value, factor):
        return value * factor + 0  # [value * factor]

    DOZEN = scale(3, 4)


assert Table.DOZEN == 12
