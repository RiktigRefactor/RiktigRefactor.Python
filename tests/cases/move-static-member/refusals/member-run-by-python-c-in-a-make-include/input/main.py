import shlex
import subprocess
import sys

import source

command = shlex.split(open("tasks.mk").read().splitlines()[1])
result = subprocess.run([sys.executable, *command[1:]], capture_output=True, text=True)
assert result.stdout.strip() == "f!", result.stderr
assert source.Source.f() == "f!"
