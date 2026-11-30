def make():
    name = "a"
    first = name  # [name]#1
    def later():
        return name
    return first, later()


assert make() == ("a", "a")
