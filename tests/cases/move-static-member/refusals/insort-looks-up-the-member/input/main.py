import bisect

added = []


class T:
    def describe(self):
        return "T"


class S:
    @staticmethod
    def insert(index, value):  # |insert
        added.append((index, value))

    def __len__(self):
        return 2

    def __getitem__(self, index):
        return [1, 5][index]


bisect.insort(S(), 3)
assert added == [(1, 3)]
