class Report:
    def __init__(self, verbose):
        self.verbose = verbose

    def run(self, lines):
        count = len(lines)
        if not self.verbose:  # |if
            count = count * 2
        return count


assert [Report(True).run([1]), Report(False).run([1])] == [1, 2]
