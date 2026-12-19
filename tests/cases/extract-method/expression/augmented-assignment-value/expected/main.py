def extracted(price, qty):
    return price * qty

def add_line(total, price, qty):
    total += extracted(price, qty)
    return total


assert add_line(1, 2, 3) == 7
