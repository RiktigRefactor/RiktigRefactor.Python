def extracted(flag, total):
    if flag:
        total = 5
    return total

def bump(flag):
    total = 1
    total = extracted(flag, total)
    return total


assert bump(True) == 5 and bump(False) == 1
