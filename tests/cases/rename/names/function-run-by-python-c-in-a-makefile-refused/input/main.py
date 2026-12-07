import shlex
import subprocess
import sys

command = shlex.split(open("Makefile").read().splitlines()[1])
result = subprocess.run([sys.executable, *command[1:]], capture_output=True, text=True)
assert result.stdout.strip() == "made", result.stderr
