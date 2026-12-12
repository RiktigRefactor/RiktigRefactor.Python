def subtotal_of(prices):
    subtotal = sum(prices)
    return subtotal

def invoice(prices, rate):
    subtotal = subtotal_of(prices)
    return subtotal + subtotal * rate


assert invoice([10, 20], 2) == 90
