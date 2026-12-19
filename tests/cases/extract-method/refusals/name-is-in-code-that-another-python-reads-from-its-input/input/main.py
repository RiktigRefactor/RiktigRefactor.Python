import subprocess
import sys

module = "prices"
output = subprocess.run(
    [sys.executable],
    input=f"import {module}\nprint(getattr({module}, 'doubled', None))",
    capture_output=True,
    text=True,
    check=True,
).stdout

assert output == "None\n"
