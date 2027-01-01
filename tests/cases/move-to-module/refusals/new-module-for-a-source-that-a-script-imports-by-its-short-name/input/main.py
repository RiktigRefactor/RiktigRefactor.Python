import app
import subprocess
import sys

subprocess.run([sys.executable, "app/run.py"], check=True)
assert app.NAME == "app"
