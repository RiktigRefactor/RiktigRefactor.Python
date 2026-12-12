def invoice(prices, rate):
    subtotal = sum(prices)
    tax = subtotal * rate  # [subtotal * rate]
    return subtotal + tax


assert invoice([10, 20], 2) == 90
