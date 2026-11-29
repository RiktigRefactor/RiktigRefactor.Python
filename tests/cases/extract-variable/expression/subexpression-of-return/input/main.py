def total_cost(price, qty, shipping):
    return price * qty + shipping  # [price * qty]


assert total_cost(2, 3, 4) == 10
