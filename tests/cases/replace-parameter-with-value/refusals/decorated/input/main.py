import functools


def passing_marker(function):
    @functools.wraps(function)
    def wrapper(text):
        return function(text, "*")

    return wrapper


@passing_marker
def tag(text, marker):  # |marker
    return marker + text


assert tag("a") == "*a"
