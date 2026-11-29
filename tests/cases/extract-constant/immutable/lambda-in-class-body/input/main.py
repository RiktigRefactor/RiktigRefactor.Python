class Greeter:
    greet = staticmethod(lambda name: "Hello, " + name)  # ["Hello, "]


assert Greeter.greet("Ana") == "Hello, Ana"
