import weakref


class T:
    def describe(self):
        return "T"


class S:
    @staticmethod
    def items():  # |items
        return []

    def count(self):
        return 0


assert len(weakref.WeakValueDictionary(S())) == 0
