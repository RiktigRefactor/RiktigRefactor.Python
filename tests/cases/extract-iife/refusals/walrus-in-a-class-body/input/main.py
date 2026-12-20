class Settings:
    doubled = (size := 5) * 2  # [(size := 5) * 2]


print(Settings.size, Settings.doubled)
assert Settings.size == 5
