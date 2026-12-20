import copy
import heapq
import json


class Task:
    def __init__(self, priority):
        self.priority = priority  # |priority

    def get_priority(self):
        return self.priority

    def __lt__(self, other):
        return self.get_priority() < other.get_priority()


tasks = []
heapq.heappush(tasks, Task(2))
heapq.heappush(tasks, copy.copy(Task(1)))
assert json.dumps(heapq.heappop(tasks), default=lambda task: task.get_priority()) == "1"
