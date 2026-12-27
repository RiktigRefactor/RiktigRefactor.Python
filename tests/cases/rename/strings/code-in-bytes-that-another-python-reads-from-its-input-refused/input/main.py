import subprocess
import sys

output = subprocess.run(
    [sys.executable],
    input=b"import prices\nprint(prices.total())",
    stdout=subprocess.PIPE,
    check=True,
).stdout

assert output.strip() == b"9"
