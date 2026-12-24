def make_point(kind):
    # [
    class Point:
        x: kind
    # ]
    return Point


print(make_point(int).__qualname__)
assert make_point(int).__annotations__ == {"x": int}
