import subprocess
import sys

from app.shop import total

subprocess.run([sys.executable, "app/run.py"], check=True)
assert total([1, 2]) == 3
