def parse(line):
    pair = key = value = None
    try:
        pair = key, value = line.split("=")  # [pair = key, value = line.split("=")]
    except ValueError:
        pass
    return pair, key, value


assert parse("a=b=c") == (["a", "b", "c"], None, None)
