def main():
    found = []
    for n in range(3):
        # [
        v = n
        d = dict(key=lambda: v)
        # ]
        found.append(d)
    return [d["key"]() for d in found]


assert main() == [2, 2, 2]
