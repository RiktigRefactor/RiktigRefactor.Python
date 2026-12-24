def greet(name, greeting=("Good "
                          "morning")):
    return greeting + " " + name


def welcome():
    text = greet("Ana")  # |greet
    return text


assert welcome() == "Good morning Ana"
