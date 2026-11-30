def greet(name, excited=False, *, times=2):
    if excited:
        name = name + "!"
    return name * times


def welcome(guest):
    return greet(times=3, name=guest)  # |greet


assert welcome("Hi") == "HiHiHi"
