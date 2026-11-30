def price(args):
    if "age" in args:  # |if
        if args["age"] < 6:
            return 0
    return 35


assert price({}) == 35
assert price({"age": 4}) == 0
assert price({"age": 40}) == 35
