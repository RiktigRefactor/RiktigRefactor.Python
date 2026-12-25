class Item:
    @property
    def name(self):
        raise AssertionError("not read")


def use(item):
    return 1  # |return


assert use(Item()) == 1
