import functools

runs = []


@functools.lru_cache(maxsize=None)
def join(a, b):  # |join
    runs.append((a, b))
    return a, b


assert join(1, 2) == join(1, 2) == (1, 2)
assert runs == [(1, 2)]
