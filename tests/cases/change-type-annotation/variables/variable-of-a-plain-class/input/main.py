class Order:
    limit: object = 3  # |limit

    def is_full(self, lines):
        return len(lines) >= self.limit


assert Order().is_full([1, 2, 3])
