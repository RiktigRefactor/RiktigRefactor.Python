def extracted(items, result):
    for item in items:
        result.append(item * 2)

def collect(items):
    result = []
    extracted(items, result)
    return result


assert collect([1, 2]) == [2, 4]
