import re

TRACE = []


def note(*parts):
    TRACE.append(" ".join(str(p) for p in parts))
    return len(TRACE)


def scan(words, stop="END"):
    longest = ""
    count = 0
    seen = set()
    skipped = 0
    position = -1
    for position, word in enumerate(words):
        if word == stop:
            note("stop at", position)
            break
        if not word or word in seen:
            skipped += 1
            continue
        seen.add(word)
        count += 1
        if len(word) > len(longest):
            longest = word
    else:
        note("no stop")
        position += 1
    return longest, count, skipped, position, sorted(seen)


def collatz(n, limit=50):
    steps = 0
    peak = n
    path = [n]
    while n != 1 and steps < limit:
        if n % 2:
            n = 3 * n + 1
        else:
            n //= 2
        steps += 1
        path.append(n)
        peak = max(peak, n)
    done = n == 1
    return steps, peak, done, path[-3:]


def parse_pairs(text):
    result = {}
    errors = []
    last_key = None
    line_no = 0
    for raw in text.splitlines():
        line_no += 1
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        key = key.strip()
        if not sep:
            errors.append((line_no, "no ="))
            continue
        try:
            number = int(value)
        except ValueError:
            if (m := re.fullmatch(r"\s*\[(.*)\]\s*", value)):
                number = [int(p) for p in m.group(1).split(",") if p.strip()]
            else:
                errors.append((line_no, "bad " + key))
                number = None
        else:
            if number < 0:
                number = 0
                errors.append((line_no, "clamped"))
        finally:
            last_key = key
        if number is not None:
            previous = result.get(key)
            result[key] = number
            if previous is not None:
                note("override", key, previous, "->", number)
    return result, errors, last_key, line_no


class Account:
    def __init__(self, owner, balance=0):
        self.owner = owner
        self.balance = balance
        self.history = []

    def apply(self, operations):
        applied = 0
        rejected = []
        fee = 0
        for kind, *args in operations:
            match kind, args:
                case "deposit", [amount] if amount > 0:
                    self.balance += amount
                    delta = amount
                case "withdraw", [amount] if amount <= self.balance:
                    self.balance -= amount
                    delta = -amount
                    fee += 1
                case "transfer", [amount, other] if amount <= self.balance:
                    self.balance -= amount
                    other.balance += amount
                    other.history.append(("in", amount))
                    delta = -amount
                case _:
                    rejected.append(kind)
                    continue
            applied += 1
            self.history.append((kind, delta))
        self.balance -= fee
        return applied, rejected, fee


def windows(values, size):
    start = 0
    best = None
    best_at = None
    total = 0
    while start + size <= len(values):
        chunk = values[start:start + size]
        total = sum(chunk)
        if best is None or total > best:
            best, best_at = total, start
        start += 1
    return best, best_at, total, start


def render_table(rows):
    widths = []
    for row in rows:
        for column, cell in enumerate(row):
            text = str(cell)
            if column == len(widths):
                widths.append(len(text))
            elif len(text) > widths[column]:
                widths[column] = len(text)
    lines = []
    separator = "+".join("-" * w for w in widths)
    first = True
    for row in rows:
        cells = [str(cell).ljust(widths[i]) for i, cell in enumerate(row)]
        lines.append("|".join(cells).rstrip())
        if first:
            lines.append(separator)
            first = False
    return lines, widths


def dedupe(items):
    kept = []
    index = 0
    removed = 0
    items = list(items)
    while index < len(items):
        current = items[index]
        if current in kept:
            del items[index]
            removed += 1
            continue
        kept.append(current)
        index += 1
    return items, removed, index


def main():
    print(scan(["a", "bbb", "", "a", "cc", "END", "zzzz"]), scan(["x", "yy"]), scan([]))
    print(collatz(6), collatz(27, 10), collatz(1))
    text = "a=1\n# c\nb = [1, 2,3]\nbroken\nc=x\na=-5\n\nd=7"
    print(parse_pairs(text))
    alice, bob = Account("alice", 10), Account("bob")
    ops = [("deposit", 5), ("withdraw", 50), ("withdraw", 3), ("transfer", 4, bob), ("close",), ("deposit", -1)]
    print(alice.apply(ops), alice.balance, bob.balance, alice.history, bob.history)
    print(windows([1, 5, 2, 8, 1, 1], 2), windows([1], 3))
    for line in render_table([("name", "qty"), ("apple", 3), ("kiwi", 12345)])[0]:
        print(line)
    print(dedupe("abacbd"))
    print(TRACE)


main()
