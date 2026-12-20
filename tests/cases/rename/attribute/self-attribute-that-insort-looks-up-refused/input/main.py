import bisect


class Rows:
    def __init__(self):
        self.added = []
        self.insert = lambda index, value: self.added.append((index, value))  # |insert

    def __len__(self):
        return 2

    def __getitem__(self, index):
        return [1, 5][index]

    def get_added(self):
        return self.added


rows = Rows()
bisect.insort(rows, 3)
assert rows.get_added() == [(1, 3)]
