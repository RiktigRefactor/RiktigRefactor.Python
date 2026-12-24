log = []


class Step:
    def __enter__(self):
        log.append("enter")

    def __exit__(self, *_):
        log.append("exit")


def run(value):
    log.append("start")
    def _extracted1(value):
        try:
            with Step():
                return log.append("body") or 10 // value
        except ZeroDivisionError as error:
            return str(type(error).__name__)
        finally:
            log.append("finally")
    return _extracted1(value)


assert run(2) == 5
assert run(0) == "ZeroDivisionError"
assert log == ["start", "enter", "body", "exit", "finally"] * 2
