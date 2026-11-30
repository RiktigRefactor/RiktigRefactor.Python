import threading

unit = "m"


def measure():
    global unit
    value = 1
    pairs = []

    def reader():
        pair = unit, value  # [unit, value]
        pairs.append(pair)

    thread = threading.Thread(target=reader)
    thread.start()
    value = 2
    unit = "cm"
    thread.join()
    return pairs[0]


assert measure() in [("m", 1), ("m", 2), ("cm", 2)]
