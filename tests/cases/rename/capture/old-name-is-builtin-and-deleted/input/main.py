len = lambda x: 99  # |len
assert len([1]) == 99
del len
print(len([1]))
assert len([1]) == 1
