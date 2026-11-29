log = []
name = "alpha"
log.append(name)
name = "beta"
log.append(name)
log.append("done")

assert log == ["alpha", "beta", "done"]
assert name == "beta"
