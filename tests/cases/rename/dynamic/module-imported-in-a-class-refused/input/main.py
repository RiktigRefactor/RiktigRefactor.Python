class Reporter:
    import lib

    def report(self):
        return self.lib.describe()


print(Reporter().report())
