def extracted(n, k):
    return n * 2 + k

double_plus = lambda n, k: extracted(n, k)

assert double_plus(3, 1) == 7
