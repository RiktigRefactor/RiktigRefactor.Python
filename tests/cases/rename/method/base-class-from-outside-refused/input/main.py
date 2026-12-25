import threading


class Job(threading.Thread):
    def run(self):  # |run
        self.done = True


job = Job()
job.start()
job.join()
assert job.done
