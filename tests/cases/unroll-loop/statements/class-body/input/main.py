seen = []


class Settings:
    for mode in ("fast", "safe"):  # |for
        seen.append(mode)


assert seen == ["fast", "safe"]
assert Settings.mode == "safe"
