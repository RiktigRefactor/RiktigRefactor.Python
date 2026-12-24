def ask():
    if (yield "a?"):  # |if
        if lambda: False:
            yield "body"


def conversation(a):
    generator = ask()
    said = [next(generator)]
    try:
        said.append(generator.send(a))
    except StopIteration:
        said.append("end")
    return said


assert conversation(True) == ["a?", "body"]
assert conversation(False) == ["a?", "end"]
