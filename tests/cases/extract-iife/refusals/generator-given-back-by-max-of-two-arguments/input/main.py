def main():
    found = []
    for n in range(3):
        # [
        v = n
        g = max((v for _ in [0]), (v for _ in [0]), key=id)
        # ]
        found.append(g)
    return [next(g) for g in found]


assert main() == [2, 2, 2]
