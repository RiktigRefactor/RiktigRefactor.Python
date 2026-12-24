def invoice(subtotal, rate):
    tax = subtotal * rate  # [subtotal * rate]
    return subtotal + tax


globals().update({"_".join(["compute", "tax"]): None})
assert invoice(100, 2) == 300
