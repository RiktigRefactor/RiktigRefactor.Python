class Order:
    def total(self):  # |total
        return 3


def describe(value):
    match value:
        case object(total=found):
            return found()
    return None


assert describe(Order()) == 3
