def enter():
    pair = 1, 2  # |pair
    with pair:
        pass


try:
    enter()
except (AttributeError, TypeError) as error:
    assert "tuple" in str(error)
