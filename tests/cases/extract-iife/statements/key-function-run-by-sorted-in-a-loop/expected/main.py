def main(rows):
    found = []
    for row in rows:
        def _extracted1(row):
            offset = len(row)
            ordered = sorted(row, key=lambda value: value - offset)
            return offset, ordered
        offset, ordered = _extracted1(row)
        found.append(ordered)
    return found


assert main([[3, 1], [2]]) == [[1, 3], [2]]
