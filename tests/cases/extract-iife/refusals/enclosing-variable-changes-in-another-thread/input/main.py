import threading


def run():
    value = "old"
    changed = threading.Event()
    waiting = threading.Event()
    seen = []

    def reader():
        waiting.set()
        # [
        changed.wait()
        seen.append(value)
        # ]

    thread = threading.Thread(target=reader)
    thread.start()
    waiting.wait()
    value = "new"
    changed.set()
    thread.join()
    return seen


assert run() == ["new"]
