def run():
    seen = 1  # |seen
    return locals()


assert run() == {"seen": 1}
