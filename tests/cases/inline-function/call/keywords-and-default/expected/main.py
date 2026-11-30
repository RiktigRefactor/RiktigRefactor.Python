def greet(name, excited=False, *, times=2):
    if excited:
        name = name + "!"
    return name * times


def welcome(guest):
    times = 3
    name = guest
    excited = False
    if excited:
        name = name + "!"
    return name * times


assert welcome("Hi") == "HiHiHi"
