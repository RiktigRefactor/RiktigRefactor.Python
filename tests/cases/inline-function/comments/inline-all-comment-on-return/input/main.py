def double(number):
    return number * 2  # Exact for ints, unlike multiplying by 2.0.


def run(a):
    return double(a)  # |double


assert run(2) == 4
