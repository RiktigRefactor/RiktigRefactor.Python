import threading


def run():
    value = "old"
    changed = threading.Event()
    waiting = threading.Event()
    seen = []

    def reader():
        waiting.set()
        # [
        ready = changed.wait()
        text = value.upper()
        # ]
        seen.append((ready, text))

    thread = threading.Thread(target=reader)
    thread.start()
    waiting.wait()
    value = "new"
    changed.set()
    thread.join()
    return seen


assert run() == [(True, "NEW")]
