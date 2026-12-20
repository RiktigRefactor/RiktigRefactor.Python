import subprocess
import sys

module = "prices"
code = f"import {module}\nprint(getattr({module}, 'doubled', None))"
output = subprocess.run(
    [sys.executable, "-c", code],
    capture_output=True,
    text=True,
    check=True,
).stdout

assert output == "None\n"
