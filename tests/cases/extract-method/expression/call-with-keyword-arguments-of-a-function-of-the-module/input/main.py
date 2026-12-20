def greet(name, *, times=2):
    return name * times


def welcome(guest):
    return greet(times=3, name=guest)  # [greet(times=3, name=guest)]


assert welcome("Hi") == "HiHiHi"
