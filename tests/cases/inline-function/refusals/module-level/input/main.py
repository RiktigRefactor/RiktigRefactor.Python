def doubled(value):
    result = value * 2
    return result


result = "kept"
size = doubled(3)  # |doubled
assert size == 6
assert result == "kept"
