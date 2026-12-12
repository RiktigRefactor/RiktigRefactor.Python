def compute_tax(subtotal, rate):
    return subtotal * rate

def invoice(prices, rate):
    subtotal = sum(prices)
    tax = compute_tax(subtotal, rate)
    return subtotal + tax


assert invoice([10, 20], 2) == 90
