def f():
    data = bytearray(b"ab")
    def _extracted1(data):
        view = memoryview(data)
        first = view[0]
        return view, first
    view, first = _extracted1(data)
    try:
        data.append(1)
        return "resized", first
    except BufferError:
        return "locked", first


assert f() == ("locked", 97)
