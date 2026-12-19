def extracted(items):
    scratch = [item * 2 for item in items]
    total = sum(scratch)
    return scratch, total

def run(items):
    scratch, total = extracted(items)
    return total


assert run([1, 2]) == 6
