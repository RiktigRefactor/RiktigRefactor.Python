import traceback


def last_line(error):
    return traceback.format_exception_only(type(error), error)[-1]


def run():
    return last_line(ValueError("a"))  # |last_line


assert run() == "ValueError: a\n"
