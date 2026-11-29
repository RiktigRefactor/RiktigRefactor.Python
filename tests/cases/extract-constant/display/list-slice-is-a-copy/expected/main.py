LETTERS = ["a", "b", "c"]


def tail():
    return LETTERS[1:]


first = tail()
first.append("d")
assert tail() == ["b", "c"]
assert tail() is not tail()
