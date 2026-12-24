import subprocess
import sys

subprocess.run([sys.executable, "tests/check_rates.py"], check=True)
