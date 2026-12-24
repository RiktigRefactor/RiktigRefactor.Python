import app.pricing
import subprocess
import sys

subprocess.run([sys.executable, "app/shop.py"], check=True)
assert app.pricing.RATE == 3
