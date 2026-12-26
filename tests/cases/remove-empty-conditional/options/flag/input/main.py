def run(verbose):
    if verbose:  # |if
        pass
    else:
        pass
    return 1


assert [run(True), run(False)] == [1, 1]
