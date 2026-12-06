import argparse


def narrow(prog):  # |prog
    return argparse.HelpFormatter(prog, width=30)


def make_parser(formatter):
    return argparse.ArgumentParser(formatter_class=formatter)


assert make_parser(narrow).format_usage().startswith("usage:")
