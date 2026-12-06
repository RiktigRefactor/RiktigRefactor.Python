import argparse


def narrow(prog):  # |prog
    return argparse.HelpFormatter(prog, width=30)


parser = argparse.ArgumentParser(formatter_class=narrow)
assert parser.format_usage().startswith("usage:")
