def limit():
    return 10  # [10]


assert limit() == 10
assert globals().get("LIMIT", 5) == 5
