class Greeter:
    def greet(self, name):
        return "hello " + name


def rude(self, name):
    return "go away " + name


def name_that_patches(greeter):
    greeter.greet = rude.__get__(greeter)
    return "ana"


def welcome(greeter):
    return greeter.greet(name_that_patches(greeter))  # [name_that_patches(greeter)]


assert welcome(Greeter()) == "hello ana"
