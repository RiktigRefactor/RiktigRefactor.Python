def extracted(items):
    return (item * 2 for item in items)

def doubled_total(items):
    return sum(extracted(items))


assert doubled_total([1, 2, 3]) == 12
