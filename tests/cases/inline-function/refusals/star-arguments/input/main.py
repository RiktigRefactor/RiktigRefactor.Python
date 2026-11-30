def add(a, b):
    return a + b


def run(values):
    return add(*values)  # |add


assert run([1, 2]) == 3
