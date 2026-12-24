def limit():
    return 10  # [10]


assert limit() == 10
assert globals().get("LIM\x49T", 5) == 5
