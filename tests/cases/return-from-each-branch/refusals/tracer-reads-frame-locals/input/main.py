import sys

seen = []


def tracer(frame, event, argument):
    if event == "return" and frame.f_code.co_name == "choose":
        seen.append(frame.f_locals.get("choice"))
    return tracer


def choose(condition):
    choice = "start"
    if condition:
        choice = "yes"
    else:
        choice = "no"
    return choice  # |choice


sys.settrace(tracer)
choose(True)
sys.settrace(None)
assert seen == ["yes"]
