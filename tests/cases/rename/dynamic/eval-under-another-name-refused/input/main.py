evaluate = eval


def double(value):  # |value
    return evaluate("value * 2", {}, {"value": value})


def triple(value):
    return (lambda run=eval: run("value * 3", {"value": value}))()


print(double(2), triple(2))
