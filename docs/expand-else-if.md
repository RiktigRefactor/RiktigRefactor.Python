# Expand Else-If

Turns an `elif` into an `else:` that holds an `if` statement, which makes a place for a statement before that `if`.
The cursor is on the `elif`.
[Collapse Else-If](collapse-else-if.md) is the reverse, and says [why both preserve behavior](collapse-else-if.md#why-it-preserves-behavior).

The clause and those after it are indented one more step (four spaces where every body is on the line of its header).
Lines that begin inside a string keep their text, and comments above the clause stay above the `else:`.
It is refused when the lines cannot be indented safely.
