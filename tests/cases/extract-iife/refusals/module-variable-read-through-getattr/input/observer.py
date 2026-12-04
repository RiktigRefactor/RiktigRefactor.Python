import sys


def status_of_main():
    return getattr(sys.modules["__main__"], "status")
