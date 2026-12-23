def counter(start):
    calls = []

    def logged(function):
        calls.append(function.__name__)
        return function

    if start is None:
        total = 0
        @logged
        def add(n):
            """Adds.

    Not indented more."""
            nonlocal total
            total += n
            return total
    elif start < 0:
        raise ValueError(start)
    else:
        total = start
        @logged
        def add(n):
            """Adds.

    Not indented more."""
            nonlocal total
            total += n
            return total
    return add, calls


add, calls = counter(None)
assert (add(1), add(2), calls) == (1, 3, ["add"])
assert add.__doc__.endswith("\n    Not indented more.") or add.__doc__.endswith("\nNot indented more.")
assert counter(5)[0](1) == 6
