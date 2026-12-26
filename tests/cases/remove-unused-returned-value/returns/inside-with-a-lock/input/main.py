import threading

lock = threading.Lock()


class Board:
    def __init__(self):
        self.guard = threading.RLock()

    def last(self):
        def pair():
            with self.guard:
                size = 2
                return size, "Win"  # |size

        size, result = pair()
        return result


def endgame(first):
    with lock:
        lead = "ahead"
        return lead, first


def score(first):
    _, result = endgame(first)
    return result


assert [score("Win"), Board().last(), lock.locked()] == ["Win", "Win", False]
