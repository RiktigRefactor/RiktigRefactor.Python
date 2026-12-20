def run():
    x = 1
    seen = []

    class Holder:
        nonlocal x
        del x

    try:
        return seen.append("read") or x  # [seen.append("read") or x]
    except NameError:
        return seen


assert run() == ["read"]
