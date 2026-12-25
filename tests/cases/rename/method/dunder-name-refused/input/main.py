class Order:
    def __len__(self):  # |__len__
        return 3


assert len(Order()) == 3
