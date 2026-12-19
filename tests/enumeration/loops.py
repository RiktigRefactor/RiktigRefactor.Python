"""Loops whose iterations depend on each other, and functions that outlive the code that made them."""

import contextlib
import functools
import re

EVENTS = []


def note(*parts):
    EVENTS.append(" ".join(str(part) for part in parts))
    return len(EVENTS)


def running_totals(numbers):
    total = 0
    last = None
    history = []
    for number in numbers:
        history.append(last)
        total += number
        last = total
    return last, history


def alternate(numbers):
    sign = 1
    flips = 0
    result = 0
    for number in numbers:
        result += sign * number
        sign = -sign
        flips += 1
        note("flip", flips, sign)
    return result


def callbacks(names):
    made = []
    for index, name in enumerate(names):
        label = name.upper()
        made.append(lambda: label)
        made.append(lambda label=label: label + str(index))
        for step in range(index):
            made.append(lambda: step)
    return [callback() for callback in made]


def lazy_rows(rows):
    pending = []
    for row in rows:
        factor = len(row)
        pending.append(value * factor for value in row)
        note("sum", sum(value * factor for value in row), sorted(row, key=lambda value: -value * factor))
    return [list(row) for row in pending]


def holders(values):
    found = []
    count = 0
    while count < len(values):
        value = values[count]
        with contextlib.nullcontext(value * 2) as doubled:

            class Holder:
                kind = "holder"
                start = count

                def get(self, extra=count):
                    return doubled + extra

        found.append(Holder())
        count += 1
    return [(holder.get(), holder.get(0), holder.start, holder.kind) for holder in found]


def carried_through_walrus(lines):
    kept = []
    previous = None
    for line in lines:
        if (match := re.match(r"(\w+)=(\d+)", line)) and match.group(1) != previous:
            previous = match.group(1)
            kept.append((previous, int(match.group(2))))
        elif match is None:
            kept.append(("?", previous))
    tops = [best := number if index == 0 else max(best, number) for index, (_, number) in enumerate(kept[:2])]
    return kept, tops, best


def fibonacci():
    current, following = 0, 1
    while True:
        received = yield current
        if received:
            current, following = 0, 1
            continue
        current, following = following, current + following


def memory(function):
    cache = {}
    misses = 0

    @functools.wraps(function)
    def wrapper(*args):
        nonlocal misses
        if args not in cache:
            misses += 1
            cache[args] = function(*args)
        return cache[args], misses

    return wrapper


@memory
def power(base, exponent):
    result = 1
    for _ in range(exponent):
        result *= base
    return result


def search(grid, wanted):
    visited = 0
    for y, row in enumerate(grid):
        for x, cell in enumerate(row):
            visited += 1
            if cell == wanted:
                break
        else:
            continue
        break
    else:
        x = y = -1
    return x, y, visited


def unwind(actions):
    depth = 0
    log = []
    for action in actions:
        try:
            depth += 1
            if action == "fail":
                raise ValueError(depth)
            if action == "skip":
                continue
            if action == "stop":
                break
            log.append((action, depth))
        except ValueError as error:
            problem = error.args[0]
            log.append(("failed", problem))
            del problem
        finally:
            depth -= 1
            log.append(depth)
    return log, depth


def windowed(values, size=2):
    window = []
    for value in values:
        window = [*window, value][-size:]
        if len(window) < size:
            continue
        first, *_, last = window
        yield last - first, {"first": first, "last": last}


def main():
    print(running_totals([1, 2, 3]), alternate([5, 3, 1]))
    print(callbacks(["a", "b", "c"]))
    print(lazy_rows([[1, 2], [3], []]))
    print(holders([4, 5]))
    print(carried_through_walrus(["a=1", "a=2", "b=7", "", "c=3"]))
    numbers = fibonacci()
    print([next(numbers) for _ in range(6)], numbers.send(True), next(numbers))
    print(power(2, 5), power(2, 5), power(3, 2))
    print(search(["abc", "def"], "e"), search(["abc"], "z"))
    print(unwind(["open", "fail", "skip", "use", "stop", "never"]))
    print(list(windowed([1, 4, 9, 16])))
    for event in EVENTS:
        print(event)


main()
