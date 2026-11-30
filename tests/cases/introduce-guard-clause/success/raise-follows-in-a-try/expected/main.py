log = []


def check(value):
    try:
        if not value:
            raise KeyError(
                value
            )
        log.append("truthy")
        raise KeyError(
            value
        )
    except KeyError as error:
        return error.args[0]
    finally:
        log.append("finally")


assert check(1) == 1
assert check(0) == 0
assert log == ["truthy", "finally", "finally"]
