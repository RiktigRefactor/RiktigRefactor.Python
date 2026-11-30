def label(box):
    return box.__tag


class Box:
    def tagged(self):
        return label(self)  # |label


box = Box()
setattr(box, "__tag", "plain")
assert box.tagged() == "plain"
