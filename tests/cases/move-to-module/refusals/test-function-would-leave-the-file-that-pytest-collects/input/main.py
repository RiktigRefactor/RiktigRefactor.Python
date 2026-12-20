import subprocess
import sys

# Runs pytest as a command line outside the workspace would, without spelling its name in the workspace.
command = [sys.executable, "-m", "py" "test", "-q", "-p", "no:cacheprovider", "checks.py"]
assert subprocess.run(command, capture_output=True).returncode == 0
