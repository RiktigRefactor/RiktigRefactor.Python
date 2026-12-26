import heapq


def update(prices):
    before = len(prices)  # [len(prices)]
    heapq.heappush(prices, 1)
    return before, len(prices)


assert update([3]) == (1, 2)
