def totals(rows):
    found = []
    for row in rows:
        def _extracted1(row, found):
            factor = len(row)
            found.append(sum(value * factor for value in row))
        _extracted1(row, found)
    return found


assert totals([[1, 2], [3]]) == [6, 3]
print(totals([[1, 2], [3]]))
