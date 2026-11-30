def run(rows):
    seen = []
    for row in rows:
        for _ in ():
            pass
        else:
            if row:  # |if
                seen.append(row)
            continue
        seen.append("unreachable")
    return seen


assert run([1, 0, 2]) == [1, 2]
