def extracted(n):
    temp = n * 2
    result = temp + 1
    del temp
    return result

def tidy(n):
    result = extracted(n)
    return result


assert tidy(2) == 5
