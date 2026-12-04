from dataclasses import dataclass, field

log = []


class Res:
    def __del__(self):
        log.append("freed")


@dataclass
class Box:
    res: object = field(default_factory=Res)


def f():
    def _extracted1():
        held = Box()
        log.append("made")
        return held
    held = _extracted1()
    log.append("end")


f()
print(log)
assert log == ["made", "end", "freed"]
