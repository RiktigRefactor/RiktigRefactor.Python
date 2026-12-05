log = []


import os


def f(path):
    held = open(path, "w")
    held.write("data")
    # [
    held = None
    log.append(open(path).read())
    # ]
    os.remove(path)


f("old-value-file.txt")
print(log)
assert log == ["data"]
