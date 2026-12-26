class Report:
    def __init__(self, verbose):
        self.verbose = verbose

    def run(self, lines):
        count = len(lines)
        if self.verbose:
            pass
        else:
            pass
        if not self.verbose:
            count = count * 2
        return count


assert [Report(True).run([1]), Report(False).run([1])] == [1, 2]
