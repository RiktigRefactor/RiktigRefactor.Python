greeting = "hello"


def run(times):
    return greeting * times


class Plugin:
    def __init__(self, label):
        self.label = label
