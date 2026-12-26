def count(sizes, i):
    before = sizes[i]  # [sizes[i]]
    sizes[i] += 1
    return before, sizes[i]


assert count([1], 0) == (1, 2)
