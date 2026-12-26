def fill(table, key):
    table[key] = key  # [key]
    return table


assert fill({}, 4) == {4: 4}
