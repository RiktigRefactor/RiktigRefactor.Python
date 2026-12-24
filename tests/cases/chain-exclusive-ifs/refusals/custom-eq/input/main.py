class Anything:
    def __eq__(self, other):
        return True


def steps(state):
    trace = []
    if state == 1:  # |if
        trace.append(1)
    if state == 2:
        trace.append(2)
    return trace


assert steps(Anything()) == [1, 2]
assert steps(2) == [2]
