import subprocess
import sys

result = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], capture_output=True, text=True)
assert result.returncode == 0, result.stdout
assert "1 passed" in result.stdout, result.stdout
