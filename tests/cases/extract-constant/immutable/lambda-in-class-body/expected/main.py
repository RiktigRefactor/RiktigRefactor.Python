GREETING = "Hello, "


class Greeter:
    greet = staticmethod(lambda name: GREETING + name)


assert Greeter.greet("Ana") == "Hello, Ana"
