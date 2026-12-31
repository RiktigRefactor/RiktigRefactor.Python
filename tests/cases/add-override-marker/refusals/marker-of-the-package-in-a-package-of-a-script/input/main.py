import subprocess
import sys

assert subprocess.run([sys.executable, "-s", "-B", "shop/report.py"]).returncode == 0

import shop.price
