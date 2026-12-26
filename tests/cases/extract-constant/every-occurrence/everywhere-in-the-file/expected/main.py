OPEN = "open"

first = OPEN


def is_open(state=OPEN):
    return state == (OPEN) or state == OPEN


class Door:
    def state(self):
        return OPEN


assert first == Door().state() and is_open() and not is_open("shut")
