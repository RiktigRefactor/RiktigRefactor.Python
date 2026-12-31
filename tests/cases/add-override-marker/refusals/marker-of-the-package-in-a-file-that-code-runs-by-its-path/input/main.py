import subprocess
import sys

import shop.checks

assert subprocess.run([sys.executable, "-s", "-B", "shop/report.py"]).returncode == 0
