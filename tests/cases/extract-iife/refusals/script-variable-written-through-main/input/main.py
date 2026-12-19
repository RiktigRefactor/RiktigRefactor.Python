import lib

count = 0
# [
count = 5
lib.increase()
seen = count
# ]
print(seen, count)
assert (seen, count) == (6, 6)
