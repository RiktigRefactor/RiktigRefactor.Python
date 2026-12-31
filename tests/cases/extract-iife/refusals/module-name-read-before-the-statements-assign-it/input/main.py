rows = [3, 0, 5]
# [
filter = list(filter(None, rows))
total = sum(filter)
# ]
assert total == 8
