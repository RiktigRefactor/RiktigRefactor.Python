def extracted(n):
    return "big" if n > 10 else "small"

def label(n):
    return extracted(n)


assert label(11) == "big" and label(1) == "small"
