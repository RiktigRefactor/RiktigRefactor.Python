def main(rows):
    found = []
    for row in rows:
        # [
        offset = len(row)
        ordered = sorted(row, key=lambda value: value - offset)
        # ]
        found.append(ordered)
    return found


assert main([[3, 1], [2]]) == [[1, 3], [2]]
