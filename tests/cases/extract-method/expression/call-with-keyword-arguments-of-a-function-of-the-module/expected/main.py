def greet(name, *, times=2):
    return name * times


def greeting(guest):
    return greet(times=3, name=guest)

def welcome(guest):
    return greeting(guest)


assert welcome("Hi") == "HiHiHi"
