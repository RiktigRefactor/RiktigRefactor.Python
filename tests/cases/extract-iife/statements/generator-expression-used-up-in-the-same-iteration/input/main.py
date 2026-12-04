def totals(rows):
    found = []
    for row in rows:
        # [
        factor = len(row)
        found.append(sum(value * factor for value in row))
        # ]
    return found


assert totals([[1, 2], [3]]) == [6, 3]
print(totals([[1, 2], [3]]))
