class Order:
    def __init__(self):
        self.total = 5  # |total

    def doubled(self):
        return self.total * 2


assert Order().doubled() == 10
