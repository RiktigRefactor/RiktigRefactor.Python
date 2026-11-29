calls = []


def run():
    unused = calls.append(1)  # |unused
    return calls


assert run() == [1]
