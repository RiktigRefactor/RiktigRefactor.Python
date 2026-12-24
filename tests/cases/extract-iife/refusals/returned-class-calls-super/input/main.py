class Animal:
    def __init__(self, name):
        self.name = name

    def speak(self):
        return self.name


def loud(base, suffix):
    # [
    class Loud(base):
        def speak(self):
            return super().speak().upper() + suffix

        def copy(self):
            return Loud(self.name)

    return Loud
    # ]


Loud = loud(Animal, "!")
assert Loud("cat").speak() == "CAT!"
assert Loud("cat").copy().speak() == "CAT!"
assert type(Loud("cat").copy()) is Loud
assert loud(Loud, "?")("cat").speak() == "CAT!?"
