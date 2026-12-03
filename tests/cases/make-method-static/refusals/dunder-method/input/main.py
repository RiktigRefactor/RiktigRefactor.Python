class Box:
    def __len__(self):  # |__len__
        return 3


assert len(Box()) == 3
