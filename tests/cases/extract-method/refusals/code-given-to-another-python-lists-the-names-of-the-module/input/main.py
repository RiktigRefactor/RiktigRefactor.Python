import subprocess
import sys

output = subprocess.run(
    [sys.executable],
    input="import prices; print(*[name for name in vars(prices) if name[0] != '_'])",
    capture_output=True,
    text=True,
    check=True,
).stdout

assert output.split() == ["price"]
