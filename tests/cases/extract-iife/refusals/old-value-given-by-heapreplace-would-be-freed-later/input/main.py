import heapq

log = []


class Res:
    def __del__(self):
        log.append("freed")


def f():
    heap = [(1, Res())]
    x = heapq.heapreplace(heap, (2, None))
    # [
    x = None
    log.append("after")
    # ]


f()

print(log)
assert log == ["freed", "after"]
