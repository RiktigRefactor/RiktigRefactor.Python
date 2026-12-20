import subprocess
import sys

output = subprocess.run(
    [sys.executable, "report"], capture_output=True, text=True, check=True
).stdout

assert output.split() == ["False"]
