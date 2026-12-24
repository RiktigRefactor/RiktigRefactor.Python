import subprocess
import sys

subprocess.run([sys.executable, "pricing/check_rates.py"], check=True)
