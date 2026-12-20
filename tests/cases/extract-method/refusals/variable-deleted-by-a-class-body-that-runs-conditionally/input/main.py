seen = []


def run():
    for i in range(2):
        x = i
        if i:
            class Holder:
                nonlocal x
                del x
        # [
        seen.append(i)
        seen.append(x)
        # ]


try:
    run()
except NameError:
    pass
assert seen == [0, 0, 1]
