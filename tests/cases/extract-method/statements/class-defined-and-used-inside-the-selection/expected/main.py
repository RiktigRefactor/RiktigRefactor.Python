def extracted(n):
    class Box:
        size = n

    result = Box.size
    return result

def build(n):
    result = extracted(n)
    return result


assert build(4) == 4
