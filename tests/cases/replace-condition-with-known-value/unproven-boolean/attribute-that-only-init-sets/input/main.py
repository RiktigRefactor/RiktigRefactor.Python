class Report:
    def __init__(self, verbose):
        self.verbose = verbose

    def log(self, line):
        lines.append(line)

    def run(self):
        if self.verbose:
            self.log("start")
            if self.verbose and len(lines) > 1:  # [self.verbose]
                return "again"
        return "done"


lines = []
assert [Report(True).run(), Report(True).run(), Report(False).run()] == ["done", "again", "done"]
