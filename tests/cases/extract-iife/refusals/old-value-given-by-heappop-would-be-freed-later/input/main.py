import heapq

log = []


class Res:
    def __del__(self):
        log.append("freed")


def f():
    heap = [(1, Res())]
    x = heapq.heappop(heap)
    # [
    x = None
    log.append("after")
    # ]


f()

print(log)
assert log == ["freed", "after"]
