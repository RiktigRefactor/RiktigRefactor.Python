import contextlib
import io


class Ledger:
    def __init__(self):
        self.entries = []
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, kind, exc, tb):
        self.closed = True
        if kind is KeyError:
            self.entries.append(("swallowed", str(exc)))
            return True
        return False

    def post(self, account, amount):
        if amount == 0:
            raise KeyError(account)
        self.entries.append((account, amount))
        return len(self.entries)


def tokenize(text):
    tokens = []
    number = ""
    depth = 0
    for position, ch in enumerate(text):
        if ch.isdigit():
            number += ch
            continue
        if number:
            tokens.append(("num", int(number)))
            number = ""
        if ch in "+-*":
            tokens.append(("op", ch))
        elif ch == "(":
            depth += 1
            tokens.append(("open", depth))
        elif ch == ")":
            tokens.append(("close", depth))
            depth -= 1
        elif not ch.isspace():
            raise SyntaxError("bad char " + ch + " at " + str(position))
    if number:
        tokens.append(("num", int(number)))
    return tokens, depth


def evaluate(tokens):
    stack = [[]]
    for kind, value in tokens:
        if kind == "open":
            stack.append([])
        elif kind == "close":
            inner = stack.pop()
            stack[-1].append(fold(inner))
        else:
            stack[-1].append(value)
    return fold(stack[0])


def fold(parts):
    result = None
    pending = None
    for part in parts:
        if isinstance(part, str):
            pending = part
        elif result is None:
            result = part
        else:
            if pending == "+":
                result = result + part
            elif pending == "-":
                result = result - part
            else:
                result = result * part
            pending = None
    return result


def transfer(ledger, moves):
    done = 0
    failed = []
    balance = {}
    for source, target, amount in moves:
        before = dict(balance)
        try:
            ledger.post(source, -amount)
            balance[source] = balance.get(source, 0) - amount
            ledger.post(target, amount)
            balance[target] = balance.get(target, 0) + amount
        except KeyError as problem:
            balance = before
            failed.append(str(problem))
        else:
            done += 1
        finally:
            checksum = sum(balance.values())
    return done, failed, balance, checksum


def batches(items, size):
    batch = []
    emitted = 0
    for item in items:
        batch.append(item)
        if len(batch) == size:
            emitted += 1
            yield emitted, batch
            batch = []
    if batch:
        emitted += 1
        yield emitted, batch


def longest_run(values):
    best = current = 0
    previous = object()
    start = best_start = 0
    index = 0
    while index < len(values):
        value = values[index]
        if value == previous:
            current += 1
        else:
            current = 1
            start = index
        if current > best:
            best = current
            best_start = start
        previous = value
        index += 1
    return best, best_start


def retry(action, attempts):
    errors = []
    attempt = 0
    outcome = None
    while attempt < attempts:
        attempt += 1
        try:
            outcome = action(attempt)
        except ValueError as err:
            errors.append(str(err))
            if attempt == attempts:
                outcome = "gave up"
        else:
            break
    return outcome, attempt, errors


def flaky(threshold):
    calls = []

    def action(n):
        calls.append(n)
        if n < threshold:
            raise ValueError("try " + str(n))
        return "ok@" + str(n)

    return action, calls


def summarize(lines):
    buffer = io.StringIO()
    width = 0
    count = 0
    with contextlib.redirect_stdout(buffer):
        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            count += 1
            width = max(width, len(stripped))
            print(str(count).rjust(2), stripped)
    text = buffer.getvalue()
    header = "-" * (width + 3)
    return header + "\n" + text + header, count


def matrix(n):
    grid = []
    diagonal = 0
    for r in range(n):
        row = []
        for c in range(n):
            cell = r * n + c
            if r == c:
                diagonal += cell
            row.append(cell)
        grid.append(row)
    transposed = [[grid[c][r] for c in range(n)] for r in range(n)]
    return grid, transposed, diagonal


def main():
    tokens, depth = tokenize("2 * (3 + 4) - (10 - (2 + 1))")
    print(len(tokens), depth, evaluate(tokens))
    try:
        tokenize("1 + x")
    except SyntaxError as err:
        print("syntax:", err)
    with Ledger() as ledger:
        print(transfer(ledger, [("a", "b", 5), ("b", "c", 0), ("c", "a", 2)]))
        ledger.post("z", 0)
        print("not reached")
    print(ledger.closed, ledger.entries)
    print(list(batches("abcdefg", 3)))
    print(longest_run([1, 1, 2, 2, 2, 3, 2, 2]), longest_run([]))
    action, calls = flaky(3)
    print(retry(action, 5), calls)
    action, calls = flaky(9)
    print(retry(action, 2), calls)
    print(*summarize(["alpha", "", "  beta gamma ", "d"]), sep="\n")
    print(matrix(3))


main()
