import shapes


def use(module):
    return module.size(3)


assert use(shapes) == 3
