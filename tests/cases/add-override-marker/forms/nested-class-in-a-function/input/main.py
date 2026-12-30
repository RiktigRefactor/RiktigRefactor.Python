from _override import override


def rounded_price():
    class Price:
        def total(self):
            return 1

    class Outer:
        class Rounded(Price):
            def total(self):  # |total
                return 2

    return Outer.Rounded()


assert rounded_price().total() == 2
