import arithmetic


def call(module):
    return module.subtract(5, 3)


assert call(arithmetic) == 2
