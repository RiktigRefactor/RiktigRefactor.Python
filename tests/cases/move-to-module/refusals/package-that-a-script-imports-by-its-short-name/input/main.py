from app.store.pricing import RATE
import subprocess
import sys

subprocess.run([sys.executable, "app/run.py"], check=True)
assert RATE == 3
