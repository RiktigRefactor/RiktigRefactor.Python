import subprocess
import sys

module = "pri" + "ces"
output = subprocess.run(
    [sys.executable],
    input=f"import {module}; print(*[name for name in vars({module}) if name[0] != '_'])",
    capture_output=True,
    text=True,
    check=True,
).stdout

assert output.split() == ["price"]
