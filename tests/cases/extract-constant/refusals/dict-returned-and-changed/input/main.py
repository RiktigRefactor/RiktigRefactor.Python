def defaults():
    return {"color": "red"}  # [{"color": "red"}]


settings = defaults()
settings["color"] = "blue"
assert defaults() == {"color": "red"}
