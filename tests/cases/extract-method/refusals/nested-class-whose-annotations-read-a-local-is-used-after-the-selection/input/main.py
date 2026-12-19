def make_point(kind):
    # [
    class Point:
        x: kind
    # ]
    return Point


assert make_point(int).__qualname__ == "make_point.<locals>.Point"
assert make_point(int).__annotations__ == {"x": int}
