import warnings

warnings.simplefilter("error")  # `10in` is a SyntaxWarning, also in the code below.


def limit():
    return 10


def is_known(codes):
    return limit()in codes  # |limit


assert is_known([10])
with open(__file__) as program:
    compile(program.read(), "main.py", "exec")
