import notes


def doubled(x):
    return x * 2

def double(x):
    return doubled(x) + 1


assert double(2) == 5
assert notes.TITLE == "notes"
