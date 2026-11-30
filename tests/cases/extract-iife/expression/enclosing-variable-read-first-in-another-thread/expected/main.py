import threading


def run():
    value = "old"
    assigned = threading.Event()
    seen = []

    def reader():
        assigned.wait()
        seen.append((lambda value: value.upper())(value))

    thread = threading.Thread(target=reader)
    thread.start()
    value = "new"
    assigned.set()
    thread.join()
    return seen


assert run() == ["NEW"]
