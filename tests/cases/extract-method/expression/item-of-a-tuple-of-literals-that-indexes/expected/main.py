class Grid:
    def __getitem__(self, key):
        return key


def extracted():
    return 3

def key_of(grid):
    return grid[1:2, extracted()]


assert key_of(Grid()) == (slice(1, 2), 3)
