import traceback


def peek():
    summary = traceback.StackSummary.extract(traceback.walk_stack(None), capture_locals=True)
    return [frame.locals["secret"] for frame in summary if frame.locals and "secret" in frame.locals]


def f():
    secret = 41  # |secret
    return peek() + [secret]


assert f() == ["41", 41]
