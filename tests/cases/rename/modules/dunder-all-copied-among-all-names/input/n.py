import lib
import names


def copy(source, target):
    vars(target).update(vars(source))


copy(names, lib)
