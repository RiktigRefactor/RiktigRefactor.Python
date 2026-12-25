first = "open"  # ["open"]


def is_open(state="open"):
    return state == ("open") or state == 'op' "en"


class Door:
    def state(self):
        return u"open"


assert first == Door().state() and is_open() and not is_open("shut")
