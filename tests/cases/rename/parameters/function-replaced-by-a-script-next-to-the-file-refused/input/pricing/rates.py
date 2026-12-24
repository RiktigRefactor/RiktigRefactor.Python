def rate_for(region, fallback=0.2):  # [fallback]
    return {"eu": 0.21}.get(region, fallback)


def total(amount, region):
    return amount * (1 + rate_for(region, fallback=0.25))
