def count_after(key):
    counts = {"a": 0}
    {"a": 0}[key] += 1  # [{"a": 0}]
    return counts


assert count_after("a") == {"a": 0}
