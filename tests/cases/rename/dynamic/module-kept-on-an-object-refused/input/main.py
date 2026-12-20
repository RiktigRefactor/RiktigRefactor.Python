import lib


class Reporter:
    def __init__(self):
        self.backend = lib

    def report(self):
        return self.backend.describe()


print(Reporter().report())
