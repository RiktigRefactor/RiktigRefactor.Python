import builtins


def patch():
    builtins.__dict__["max"] = lambda *numbers: "patched"
    return 5


def largest():
    return max(1, patch())  # [patch()]


assert largest() == 5
