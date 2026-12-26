class Job:
    def __init__(self):
        self.active = True


class Budget:
    def __init__(self, job):
        self.job = job

    def __neg__(self):
        self.job.active = False
        return self


def run(job, budget):
    if job.active:
        spent = -budget
        if job.active:  # [job.active]
            return "still active"
    return "stopped"


job = Job()
assert run(job, Budget(job)) == "stopped"
