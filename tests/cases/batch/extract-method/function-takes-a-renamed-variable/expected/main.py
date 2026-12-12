def freight(mass, rate):
    return mass * rate

def shipping_cost(mass, rate):
    cost = freight(mass, rate)
    return cost + 5


assert shipping_cost(2, 3) == 11
