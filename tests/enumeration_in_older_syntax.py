"""The programs of the enumeration without the match statement, which is new in Python 3.10, and without assignment
expressions and positional-only parameters, which are new in Python 3.8."""

import re
import textwrap

_IN_PLACE_OF_MATCH = {
    "match kind, args:": """
        if kind == "deposit" and len(args) == 1 and args[0] > 0:
            [amount] = args
            self.balance += amount
            delta = amount
        elif kind == "withdraw" and len(args) == 1 and args[0] <= self.balance:
            [amount] = args
            self.balance -= amount
            delta = -amount
            fee += 1
        elif kind == "transfer" and len(args) == 2 and args[0] <= self.balance:
            [amount, other] = args
            self.balance -= amount
            other.balance += amount
            other.history.append(("in", amount))
            delta = -amount
        else:
            rejected.append(kind)
            continue
        """,
    "match subject:": """
        missing = object()
        is_mapping = isinstance(subject, collections.abc.Mapping)
        size = subject.get("size", missing) if is_mapping else missing
        if size is not missing:
            return f"size {size}"
        elif isinstance(subject, AsyncGenerator):
            return "steps"
        else:
            return "other"
        """,
    "match shape:": """
        if isinstance(shape, Square):
            side = shape.side
            print("square", side, shape.grow(by=side).side)
        else:
            print("other", shape.grow(by=1).side)
        """,
    "match order.status, len(order.items):": """
        st, n = order.status, len(order.items)
        if st == Status.NEW and n == 0:
            return "empty"
        elif st == Status.NEW and n > 2:
            return "big new"
        elif st in (Status.PAID, Status.SHIPPED):
            return "done " + str(st.value) + " x" + str(n)
        else:
            return "small new"
        """,
    "match character:": """
        if character == "-":
            state = "dash"
        elif character in ("a", "b", "x") and state != "dash":
            found = character
            state = "letter " + found
        elif character.isdigit():
            digit = character
            state = "digit " + digit
        else:
            state = "other"
        """,
}
_MATCH_STATEMENT = re.compile(
    r"^(?P<indentation> *)(?P<header>match .*:)\n(?:(?P=indentation) +.*\n|\n(?=(?P=indentation) ))+",
    re.MULTILINE,
)


def without_match(text: str) -> str:
    return _MATCH_STATEMENT.sub(
        lambda match: textwrap.indent(
            textwrap.dedent(_IN_PLACE_OF_MATCH[match["header"]]).lstrip("\n"),
            match["indentation"],
        ),
        text,
    )


_IN_PYTHON_3_7 = {
    r"""
            if (m := re.fullmatch(r"\s*\[(.*)\]\s*", value)):
""": r"""
            m = re.fullmatch(r"\s*\[(.*)\]\s*", value)
            if m:
""",
    r"""
        if (match := re.match(r"(\w+)=(\d+)", line)) and match.group(1) != previous:
""": r"""
        match = re.match(r"(\w+)=(\d+)", line)
        if match and match.group(1) != previous:
""",
    """
    tops = [best := number if index == 0 else max(best, number) for index, (_, number) in enumerate(kept[:2])]
""": """
    tops = []
    for index, (_, number) in enumerate(kept[:2]):
        best = number if index == 0 else max(best, number)
        tops.append(best)
""",
    "def scaled(value, /, by=2,": "def scaled(value, by=2,",
}


def without_syntax_of_python_3_8(text: str) -> str:
    for new, old in _IN_PYTHON_3_7.items():
        text = text.replace(new, old)
    return text
