def f():
    item = 1
    item = 2  # |item
    del item
    try:
        return item
    except UnboundLocalError:
        return "deleted"


assert f() == "deleted"
