def readers(flags):
    result = []
    for flag in flags:
        if flag:  # |if
            name = "yes"
            result.append((lambda: name, [lambda n=n: (name, n) for n in (1, 2)]))
        else:
            name = "no"
            result.append((lambda: name, [lambda n=n: (name, n) for n in (1, 2)]))
    return result


made = readers([True, True, False])
assert [read() for read, _ in made] == ["no", "no", "no"]
assert [[read() for read in others] for _, others in made] == [[("no", 1), ("no", 2)]] * 3
assert len({read for read, _ in made}) == 3
