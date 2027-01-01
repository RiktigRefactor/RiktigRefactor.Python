# Join Nested Ifs

Turns an `if` whose body is only another `if` into one `if` whose condition is an `and`.
The cursor is on the outer `if` or `elif`.
[Split And-Condition](split-and-condition.md) is the reverse, and says [why both preserve behavior](split-and-condition.md#why-it-preserves-behavior), and which operands Python 3.5 and 3.6 refuse.

Neither `if` may have an `else` or `elif` (an outer `elif` with none after it joins too).
An operand gets parentheses when `and` would take it apart or it spans lines.
The new syntax tree must be the old one with only the outer `if` replaced.

The joined header keeps the inner header's ending comment; comments after the outer header or between the headers, and blank lines there, are dropped.
It is also refused when a backslash is between the headers, or the body cannot be [re-indented safely](split-and-condition.md#layout).
