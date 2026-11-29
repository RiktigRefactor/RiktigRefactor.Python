seen = []


class Settings:
    mode = "fast"
    seen.append(mode)
    mode = "safe"
    seen.append(mode)


assert seen == ["fast", "safe"]
assert Settings.mode == "safe"
