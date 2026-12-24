class Grid:
    def __getitem__(self, key):
        return key


def key_of(grid):
    return grid[1:2, 3]  # [3]


assert key_of(Grid()) == (slice(1, 2), 3)
