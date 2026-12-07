kept = []


def sorted(xs, key):
    kept.append(key)
    return list(xs)


def main():
    for n in range(3):
        # [
        v = n
        sorted([1], key=lambda x: v)
        # ]
    return [key(0) for key in kept]


assert main() == [2, 2, 2]
