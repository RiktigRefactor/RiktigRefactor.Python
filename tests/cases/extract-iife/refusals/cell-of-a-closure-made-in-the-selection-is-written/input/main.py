def make():
    count = 1

    def before():
        return count

    # [
    inside = lambda: count
    # ]
    return before, inside


before, inside = make()
inside.__closure__[0].cell_contents = 2
assert inside() == 2
assert before() == 2
