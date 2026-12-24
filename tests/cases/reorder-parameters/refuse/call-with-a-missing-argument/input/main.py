def subtract(a, b):  # |subtract
    return a - b


try:
    subtract(5)
except TypeError as error:
    assert "'b'" in str(error)
else:
    raise AssertionError
