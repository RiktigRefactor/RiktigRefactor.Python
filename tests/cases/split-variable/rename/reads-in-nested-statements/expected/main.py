def total(items):
    scale = 1
    factor = 3
    result = 0
    for item in items:
        if item:
            result += item * factor
    try:
        result += factor
    except Exception:
        result -= factor
    return result


assert total([1, 2]) == 12
