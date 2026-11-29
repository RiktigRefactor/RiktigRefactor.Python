log = []
for name in ("alpha", "beta"):  # |for
    log.append(name)
else:
    log.append("done")

assert log == ["alpha", "beta", "done"]
assert name == "beta"
