import contextlib


def extracted(lines, log):
    with contextlib.nullcontext(lines) as source:
        log.append(len(source))
    return source

def run(lines, log):
    source = extracted(lines, log)
    return log


assert run([1, 2], []) == [2]
