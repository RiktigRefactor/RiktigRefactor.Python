from _override import override


class Price:
    def __eq__(self, other):  # |__eq__
        return True


assert Price() == 1
