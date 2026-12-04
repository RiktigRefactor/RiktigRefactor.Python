import io


def f():
    buffer = io.BytesIO(b"ab")
    # [
    view = buffer.getbuffer()
    first = view[0]
    # ]
    try:
        buffer.write(b"abc")
        return "resized", first
    except BufferError:
        return "locked", first


assert f() == ("locked", 97)
