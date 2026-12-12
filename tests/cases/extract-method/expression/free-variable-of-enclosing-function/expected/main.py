def extracted(count, step):
    return count + step

def make_peek(step):
    count = 10

    def peek():
        return extracted(count, step)

    return peek


assert make_peek(5)() == 15
