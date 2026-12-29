import traceback


def last_line(error):
    return traceback.format_exception_only(type(error), error)[-1]


def run():
    error = ValueError("a")
    return traceback.format_exception_only(type(error), error)[-1]


assert run() == "ValueError: a\n"
