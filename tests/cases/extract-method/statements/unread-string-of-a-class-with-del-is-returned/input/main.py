log = []


class Noisy(str):
    def __del__(self):
        log.append("freed")


class Label:
    def __format__(self, specification):
        return Noisy("label")


def describe(label):
    # [
    text = f"{label}"
    size = len(text)
    # ]
    log.append("after")
    return size


assert describe(Label()) == 5
assert log == ["after", "freed"]
