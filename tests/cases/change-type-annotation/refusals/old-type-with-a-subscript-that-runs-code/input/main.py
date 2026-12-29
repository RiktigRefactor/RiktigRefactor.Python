trace = []


class Money:
    def __class_getitem__(cls, currency):
        trace.append(currency)
        return cls


def double(price: Money["EUR"]):  # |price
    return price * 2


assert double(2) == 4
assert trace == ["EUR"]
