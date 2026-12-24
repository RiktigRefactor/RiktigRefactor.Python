def greet(name, greeting=("Good "
                          "morning")):
    return greeting + " " + name


def welcome():
    name = "Ana"
    greeting = ("Good "
                          "morning")
    text = greeting + " " + name
    return text


assert welcome() == "Good morning Ana"
