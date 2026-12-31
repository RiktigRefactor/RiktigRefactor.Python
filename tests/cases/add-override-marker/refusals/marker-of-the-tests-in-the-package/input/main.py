import os
import shutil
import subprocess
import sys
import tempfile

import shop.tests.check_repr

assert shop.tests.check_repr.Price().total() == 1

# Users get the package without its tests.
with tempfile.TemporaryDirectory() as directory:
    installed = os.path.join(directory, "shop")
    shutil.copytree("shop", installed, ignore=shutil.ignore_patterns("tests"))
    command = [sys.executable, "-s", "-B", "-c", "import shop.rounded"]
    assert subprocess.run(command, cwd=directory).returncode == 0
