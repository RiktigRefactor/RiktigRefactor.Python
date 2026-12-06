import atexit


class Goodbye:
    def __init__(self, message="bye"):  # |message
        self.message = message


atexit.register(Goodbye)
assert Goodbye().message == "bye"
