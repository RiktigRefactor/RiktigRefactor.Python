def flat(rows):
    return [cell for line in rows for cell in line]  # [line]#2


assert flat([[1], [2, 3]]) == [1, 2, 3]
