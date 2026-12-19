import subprocess
import sys

subprocess.run([sys.executable, "-m", "doctest", "prices.py"], check=True)
