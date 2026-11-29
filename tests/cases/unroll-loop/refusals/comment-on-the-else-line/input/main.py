out = []
for index in range(2):  # |for
    out.append(index)
else:  # after both passes
    out.append("done")

assert out == [0, 1, "done"]
