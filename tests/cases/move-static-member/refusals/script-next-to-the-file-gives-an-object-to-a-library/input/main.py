import subprocess
import sys

subprocess.run([sys.executable, "tools/pack.py"], check=True)
