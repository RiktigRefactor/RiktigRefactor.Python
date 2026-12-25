calls = []


class Report:
    @property
    def verbose(self):
        calls.append("verbose")
        return True

    def run(self):
        return 1  # |return


assert Report().run() == 1
assert calls == []
