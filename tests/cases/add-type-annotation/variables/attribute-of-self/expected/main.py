class Counter:
    def __init__(self):
        self.count: int = 0


assert vars(Counter()) == {"count": 0}
