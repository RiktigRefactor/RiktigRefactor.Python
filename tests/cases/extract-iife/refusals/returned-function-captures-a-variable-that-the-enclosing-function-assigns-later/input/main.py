def make():
    rate = 1

    def decorate(function):
        # [
        def wrapper(amount):
            return function(amount) * rate

        return wrapper
        # ]

    price = decorate(lambda amount: amount)
    rate = 5
    return price


assert make()(2) == 10
