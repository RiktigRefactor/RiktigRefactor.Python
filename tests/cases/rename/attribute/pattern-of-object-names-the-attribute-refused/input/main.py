class Order:
    def __init__(self):
        self.total = 3  # |total

    def doubled(self):
        return self.total * 2


def describe(value):
    match value:
        case object(total=3):
            return "three"
    return "other"


assert describe(Order()) == "three"
assert Order().doubled() == 6
