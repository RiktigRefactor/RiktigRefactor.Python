def total(items):
    scale = 1
    scale = 3  # |scale
    result = 0
    for item in items:
        if item:
            result += item * scale
    try:
        result += scale
    except Exception:
        result -= scale
    return result


assert total([1, 2]) == 12
