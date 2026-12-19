def f():
    data = bytearray(b"ab")
    # [
    view = memoryview(data)
    first = view[0]
    # ]
    try:
        data.append(1)
        return "resized", first
    except BufferError:
        return "locked", first


assert f() == ("locked", 97)
