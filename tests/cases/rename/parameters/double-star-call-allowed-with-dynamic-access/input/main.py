def pass_through(function):
    def wrapper(*args, **kwargs):
        return function(*args, **kwargs)

    return wrapper


@pass_through
def unrelated():
    return 1


def run(x):  # |x
    return x + 1


also_run = run
assert unrelated() == 1
assert also_run(1) == 2
