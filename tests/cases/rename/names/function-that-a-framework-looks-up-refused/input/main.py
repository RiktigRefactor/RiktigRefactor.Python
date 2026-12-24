import subprocess
import sys

command = "import migration; print(migration.up" + "grade())"
assert subprocess.check_output([sys.executable, "-B", "-c", command]).split() == [b"done"]
