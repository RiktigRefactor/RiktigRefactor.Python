def double(price: (Money := int)):  # |price
    return price * 2


assert double(Money("2")) == 4
