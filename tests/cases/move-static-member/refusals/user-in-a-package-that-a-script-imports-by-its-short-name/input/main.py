import subprocess
import sys

from app.store.target import Target

subprocess.run([sys.executable, "app/run.py"], check=True)
assert Target.kind == "target"
