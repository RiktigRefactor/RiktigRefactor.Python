def outer():
    def helper():  # |helper
        return "nested"

    return helper()
