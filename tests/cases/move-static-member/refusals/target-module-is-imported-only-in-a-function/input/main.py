from lib import Source

print("main")


def rarely():
    import target


assert Source.LIMIT == 1
print(Source.LIMIT)
