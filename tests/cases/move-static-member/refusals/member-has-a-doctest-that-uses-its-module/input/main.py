import subprocess
import sys

for file in ["a.py", "b.py"]:
    subprocess.run([sys.executable, "-m", "doctest", file], check=True)
