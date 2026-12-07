import subprocess
import sys

result = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "warning_checks.py"], capture_output=True, text=True)
assert result.returncode == 0, result.stdout + result.stderr
