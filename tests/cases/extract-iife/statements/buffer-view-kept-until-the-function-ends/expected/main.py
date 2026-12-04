import io


def f():
    buffer = io.BytesIO(b"ab")
    def _extracted1(buffer):
        view = buffer.getbuffer()
        first = view[0]
        return view, first
    view, first = _extracted1(buffer)
    try:
        buffer.write(b"abc")
        return "resized", first
    except BufferError:
        return "locked", first


assert f() == ("locked", 97)
