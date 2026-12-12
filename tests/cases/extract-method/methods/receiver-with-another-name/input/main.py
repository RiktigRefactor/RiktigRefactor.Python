class Pet:
    def __init__(this, name):
        this.name = name

    def label(this, prefix):
        return prefix + this.name.upper()  # [this.name.upper()]


assert Pet("rex").label("> ") == "> REX"
