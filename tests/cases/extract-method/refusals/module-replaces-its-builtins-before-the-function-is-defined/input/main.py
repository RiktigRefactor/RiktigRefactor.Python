class Safe:
    global __builtins__
    import safe as __builtins__

    def m(self, v):
        return abs(v)  # [abs(v)]


assert Safe().m(-1) == "blocked"
