import threading

results = []


def work(size):  # |size
    results.append(size)


thread = threading.Thread(target=work, kwargs={"size": 3})
thread.start()
thread.join()
assert results == [3]
print(results)
