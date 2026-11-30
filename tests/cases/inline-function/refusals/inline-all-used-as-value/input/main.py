def double(number):
    return number * 2


def run(values):
    return list(map(double, values)) + [double(1)]  # |double#2


assert run([1]) == [2, 2]
