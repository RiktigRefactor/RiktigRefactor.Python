class Report:
    def __init__(self, verbose):
        self.verbose = verbose

    def stop(self):
        self.verbose = False

    def run(self):
        if self.verbose:
            self.stop()
            if self.verbose:  # [self.verbose]
                return "still"
        return "stopped"


assert Report(True).run() == "stopped"
