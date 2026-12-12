def name_of(this):
    return this.name.upper()

class Pet:
    def __init__(this, name):
        this.name = name

    def label(this, prefix):
        return prefix + name_of(this)


assert Pet("rex").label("> ") == "> REX"
