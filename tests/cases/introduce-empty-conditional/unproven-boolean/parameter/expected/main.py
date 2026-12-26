def run(lines, verbose):
    count = len(lines)
    if verbose:
        pass
    else:
        pass
    if verbose:
        count = count * 2
    return count


assert [run([1], True), run([1], False)] == [2, 1]
