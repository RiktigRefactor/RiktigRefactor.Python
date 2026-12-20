__lazy_modules__ = ["noisy"]
from noisy import count
# [
print("before the first use")
count = count + 1
# ]
print(count)
assert count == 4
