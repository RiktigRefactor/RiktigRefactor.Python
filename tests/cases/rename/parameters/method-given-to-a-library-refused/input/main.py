import threading


class Worker:
    def __init__(self):
        self.done = 0

    def run(self, count=3):  # |count
        self.done += count


worker = Worker()
thread = threading.Thread(target=worker.run)
thread.start()
thread.join()
assert worker.done == 3
