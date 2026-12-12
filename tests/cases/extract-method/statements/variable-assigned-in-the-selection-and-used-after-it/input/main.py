def invoice(prices, rate):
    # [
    subtotal = sum(prices)
    # ]
    return subtotal + subtotal * rate


assert invoice([10, 20], 2) == 90
