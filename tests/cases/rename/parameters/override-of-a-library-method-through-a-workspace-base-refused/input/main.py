import argparse


class Formatter(argparse.HelpFormatter):
    pass


class Narrow(Formatter):
    def __init__(self, prog):  # |prog
        super().__init__(prog, width=30)


parser = argparse.ArgumentParser(formatter_class=Narrow)
assert parser.format_usage().startswith("usage:")
