class Settings:
    def __init__(self):
        self.keys = lambda: ["debug"]  # |keys

    def __getitem__(self, name):
        return True


def start(**options):
    return options


assert start(**Settings()) == {"debug": True}
assert {**Settings()} == dict(Settings()) == {"debug": True}
