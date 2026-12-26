import contextlib


@contextlib.contextmanager
def ignoring_errors():
    try:
        yield
    except ValueError:
        pass


def endgame(first):
    with ignoring_errors():
        lead = "ahead"
        return lead, int(first)  # |lead


def score(first):
    lead, result = endgame(first)
    return result


assert score("5") == 5
try:
    score("five")
except TypeError:
    pass
else:
    raise AssertionError
