"""npm always packs the root README.md, so the short one for npm takes its place while packing.

Usage: python npm/pack_readme.py swap      puts npm/README.md in its place
       python npm/pack_readme.py restore   puts it back
"""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
MAIN_README_WHILE_PACKING = ROOT / ".ignore" / "README.md"

if sys.argv[1] == "swap":
    if MAIN_README_WHILE_PACKING.exists():
        sys.exit(
            f"An earlier pack failed: move {MAIN_README_WHILE_PACKING} back to {README} first."
        )
    MAIN_README_WHILE_PACKING.parent.mkdir(exist_ok=True)
    shutil.copyfile(README, MAIN_README_WHILE_PACKING)
    shutil.copyfile(ROOT / "npm" / "README.md", README)
else:
    MAIN_README_WHILE_PACKING.replace(README)
