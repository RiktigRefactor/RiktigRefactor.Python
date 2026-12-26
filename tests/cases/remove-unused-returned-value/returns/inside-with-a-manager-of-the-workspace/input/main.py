import contextlib


class Closing:
    def __enter__(self):
        return self

    def __exit__(self, *error):
        log.append("closed")


@contextlib.contextmanager
def noted(name):
    log.append(name)
    try:
        yield
    finally:
        log.append("end of " + name)


log = []


def endgame(first):
    with Closing(), noted("endgame"):
        lead = "ahead"
        return lead, first  # |lead


def score(first):
    lead, result = endgame(first)
    return result


assert score("Win") == "Win"
assert log == ["endgame", "end of endgame", "closed"]
