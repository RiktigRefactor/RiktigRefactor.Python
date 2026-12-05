import pathlib
import subprocess
import sys

import lib

report = pathlib.Path(__file__).with_name("report")
output = subprocess.run([sys.executable, str(report)], capture_output=True, text=True).stdout
assert output.strip() == lib.describe()
