import subprocess
import sys

from app import shop
from app.pricing import RATE

subprocess.run([sys.executable, "app/run.py"], check=True)
assert shop.bill() == RATE
