state = 1
trace = []


def advance():
    global state
    state = 2


if state == 1:  # |if
    trace.append(1)
    advance()
if state == 2:
    trace.append(2)

assert trace == [1, 2]
