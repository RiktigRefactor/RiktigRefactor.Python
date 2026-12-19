def extracted(a, b):
    return a, b

def pair(a, b):
    result = extracted(a, b)
    return result


assert pair(1, 2) == (1, 2)
