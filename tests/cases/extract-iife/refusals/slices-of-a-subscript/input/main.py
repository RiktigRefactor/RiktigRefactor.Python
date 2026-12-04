class Grid:
    def __getitem__(self, key):
        return key


grid = Grid()
cell = grid[1:2, 3]  # [1:2, 3]
print(cell)
assert cell == (slice(1, 2), 3)
