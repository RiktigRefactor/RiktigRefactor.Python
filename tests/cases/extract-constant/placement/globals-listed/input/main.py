def limit():
    return 10  # [10]


assert limit() == 10
assert "limit" in sorted(globals())
