try:
    from settings_of_the_site import *
except ImportError:
    pass


def limit():
    return 10  # [10]


assert limit() == 10
