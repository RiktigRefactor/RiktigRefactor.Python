import inspect


def f():
    secret = 41  # |secret
    raise ValueError(secret)


try:
    f()
except ValueError as error:
    assert inspect.getargvalues(error.__traceback__.tb_next.tb_frame).locals["secret"] == 41
