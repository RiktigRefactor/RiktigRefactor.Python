log = []


class Res:
    def __del__(self):
        log.append("freed")


holder = {"k": Res()}
held = holder["k"]
holder.clear()
# [
held = None
log.append("after")
# ]
print(log)
assert log == ["freed", "after"]
