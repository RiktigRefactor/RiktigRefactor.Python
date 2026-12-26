def fill(table, key):
    unit = key
    table[unit] = unit
    return table


assert fill({}, 4) == {4: 4}
