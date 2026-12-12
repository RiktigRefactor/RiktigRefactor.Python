def weighted(row, weight, bonus):
    return sum(row) * weight + bonus

def totals(rows, weight):
    def total(row, bonus):
        return weighted(row, weight, bonus)

    return [total(row, 1) for row in rows]


assert totals([[1, 2], [3]], 10) == [31, 31]
