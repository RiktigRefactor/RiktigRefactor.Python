import gc


def make():
    count = 1

    def before():
        return count

    # [
    inside = lambda: count
    # ]
    return before, inside


before, inside = make()
cell = next(found for found in gc.get_referents(inside.__getattribute__("__clo" + "sure__")))
setattr(cell, "cell_contents", 2)
assert inside() == 2
assert before() == 2
