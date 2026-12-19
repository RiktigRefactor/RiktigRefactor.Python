from inspect import getclosurevars

secret = 41  # |secret


def inner():
    return secret


assert getclosurevars(inner).globals["secret"] == 41
