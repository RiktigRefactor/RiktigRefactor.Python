def f(items, act):
    if items:
        act()
        if items:  # [items]
            return "still"
        return "gone"
    return "empty"


todo = [1]
assert f(todo, todo.clear) == "gone"
