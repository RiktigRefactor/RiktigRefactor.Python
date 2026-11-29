def tail():
    return ["a", "b", "c"][1:]  # [["a", "b", "c"]]


first = tail()
first.append("d")
assert tail() == ["b", "c"]
assert tail() is not tail()
