import pricing


def rate():  # |rate
    try:
        raise ValueError
    except ValueError as error:
        return error.__traceback__.tb_frame.f_globals["RATE"]


RATE = 3
assert rate() == 3
