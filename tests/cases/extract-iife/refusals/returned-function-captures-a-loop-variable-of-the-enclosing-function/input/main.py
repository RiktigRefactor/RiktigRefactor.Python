def make():
    prices = []
    for rate in (1, 5):

        def decorate(function):
            # [
            def wrapper(amount):
                return function(amount) * rate

            return wrapper
            # ]

        prices.append(decorate(lambda amount: amount))
    return prices


assert [price(2) for price in make()] == [10, 10]
