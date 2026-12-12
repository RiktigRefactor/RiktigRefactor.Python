def observe(log, label):
    log.append(label)
    return label


def extracted(log):
    return observe(log, "a") + observe(log, "b")

def run():
    log = []
    both = extracted(log)
    assert log == ["a", "b"]
    return both


assert run() == "ab"
