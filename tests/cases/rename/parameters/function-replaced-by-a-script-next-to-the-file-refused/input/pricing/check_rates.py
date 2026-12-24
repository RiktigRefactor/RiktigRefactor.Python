import rates


def flat_rate(region, fallback=0.0):
    return fallback


rates.rate_for = flat_rate
assert rates.total(100, "us") == 125.0
