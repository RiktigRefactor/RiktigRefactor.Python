class OrderError(Exception):
    def total(self):  # |total
        return 1


assert OrderError().total() == 1
