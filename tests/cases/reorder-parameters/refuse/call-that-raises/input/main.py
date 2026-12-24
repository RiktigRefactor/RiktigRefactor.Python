def subtract(a, b):  # |subtract
    return a - b


try:
    subtract(5, a=3)
except TypeError as error:
    assert "multiple values for argument 'a'" in str(error)
else:
    raise AssertionError
