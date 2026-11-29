def limit():
    return 10  # [10]


assert limit() == 10
assert [name for name in globals() if name.isupper()] == []
