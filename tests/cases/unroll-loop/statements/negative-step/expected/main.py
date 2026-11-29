def countdown():
    out = []
    step = 3
    out.append(step)
    step = 2
    out.append(step)
    step = 1
    out.append(step)
    return out


assert countdown() == [3, 2, 1]
