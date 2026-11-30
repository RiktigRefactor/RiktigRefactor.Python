def greet():
    return "hello"


def call():
    return greet()  # |greet


def shout():
    return "HELLO"


greet = shout
assert call() == "HELLO"
