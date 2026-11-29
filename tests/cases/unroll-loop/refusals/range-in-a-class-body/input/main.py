class Grid:
    cells = []
    for column in range(2):  # |for
        cells.append(column)


assert Grid.cells == [0, 1]
