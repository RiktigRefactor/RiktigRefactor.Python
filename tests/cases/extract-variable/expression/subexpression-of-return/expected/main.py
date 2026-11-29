def total_cost(price, qty, shipping):
    subtotal = price * qty
    return subtotal + shipping


assert total_cost(2, 3, 4) == 10
