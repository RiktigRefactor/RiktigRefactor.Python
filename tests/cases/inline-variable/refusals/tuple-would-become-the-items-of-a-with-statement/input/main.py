def enter():
    pair = 1, 2  # |pair
    with pair:
        pass


try:
    enter()
except (AttributeError, TypeError):
    pass  # A tuple is not a context manager.
else:
    raise AssertionError("a tuple was entered")
