"""Repeats the attacks of the corpus with the running Python, or with an older one: --python 3.7 or --python 3.5."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from quick_check import ROOT, older_python

CORPUS = Path("tests", "corpus")


def main() -> int:
    arguments = sys.argv[1:]
    if arguments[:1] != ["--python"]:
        return run(sys.executable, ROOT, arguments)
    version, *others = arguments[1:]
    if version != "3.5":
        return run(older_python(version), ROOT, others)
    with tempfile.TemporaryDirectory() as directory:
        copy = Path(directory, "copy")
        make_copy = [sys.executable, "npm/older_python.py", "--with-tests", str(copy)]
        subprocess.run(make_copy, cwd=ROOT, check=True)
        verdicts = ["--verdicts", str(ROOT / CORPUS / "verdicts")]
        return run(older_python(version), copy, [*verdicts, *others])


def run(python: str, repository: Path, arguments: list[str]) -> int:
    environment = {**os.environ, "PYTHONPATH": str(repository / "src")}
    script = str(repository / CORPUS / "run_corpus.py")
    return subprocess.run(
        [python, script, *arguments], env=environment, check=False
    ).returncode


if __name__ == "__main__":
    sys.exit(main())
