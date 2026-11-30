def names():
    import json  # |json
    return locals()


assert "json" in names()
