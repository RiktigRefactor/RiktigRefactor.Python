def price(amount):
    return amount * 2 + 1  # [amount * 2]


from pricing import __dict__ as own_namespace

own_namespace["doub" + "led"] = None
