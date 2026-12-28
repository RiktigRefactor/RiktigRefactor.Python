"""Finds out how new programs must run, and leaves out those that cannot be compared; see docs/corpus.md."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from corpus_format import PROGRAMS, Program, read_programs, write_programs
from program_runner import (
    TIMED_OUT,
    ForkingRunner,
    Outcome,
    run_in_its_own_process,
    write_files,
)
from run_corpus import restart_with_fixed_environment

OLDEST = {
    (3, minor): Path.home() / ".cache/riktigrefactor" / f"python-3.{minor}/bin/python"
    for minor in (5, 7)
}
"""As `mise run quick-check` gets them."""


def installed_pythons() -> dict[tuple[int, int], str]:
    found = {version: str(path) for version, path in OLDEST.items() if path.exists()}
    for minor in range(8, sys.version_info[1]):
        search = ["uv", "python", "find", "--no-project", f"3.{minor}"]
        python = subprocess.run(search, stdout=subprocess.PIPE, check=False).stdout
        if python:
            found[3, minor] = python.decode().strip()
    return found


class Preparer:
    def __init__(self, scratch: Path) -> None:
        self._forking_runner = ForkingRunner(scratch)
        self._directories = [scratch / name for name in ("one", "another")]
        for directory in self._directories:
            directory.mkdir()

    def prepare(
        self, program: Program, pythons: dict[tuple[int, int], str]
    ) -> str | None:
        """Why the program does not belong in the corpus, if so."""
        outcomes = [self._run(program, directory) for directory in self._directories]
        if outcomes[0].exit_code == TIMED_OUT:
            return "does not end"
        if outcomes[0] != outcomes[1]:
            return "does something else each time"
        directory = self._directories[0]
        write_files(directory, program.files)
        forked = self._forking_runner.run(directory, program.entry)
        program.needs_own_process = forked != outcomes[0]
        program.minimum_python = sys.version_info[:2]
        for version, python in sorted(pythons.items()):
            outcome = self._run(program, directory, python)
            if outcome.exit_code == 0 or _ends_like(outcome, outcomes[0]):
                program.minimum_python = version
                break
        return None

    def _run(
        self, program: Program, directory: Path, python: str | None = None
    ) -> Outcome:
        write_files(directory, program.files)
        return run_in_its_own_process(
            directory, program.entry, program.python_flags, python
        )


def _ends_like(one: Outcome, other: Outcome) -> bool:
    return (one.exit_code, one.exception) == (other.exit_code, other.exception)


def main() -> int:
    """The arguments are the files to prepare, by their stem; without one, all."""
    restart_with_fixed_environment()
    paths = [PROGRAMS / f"{stem}.txt" for stem in sys.argv[1:]]
    pythons = installed_pythons()
    print("Python versions:", *("{}.{}".format(*version) for version in pythons))
    workers = os.cpu_count() or 1
    scratch = Path(tempfile.mkdtemp())
    preparers = []
    for number in range(workers):
        directory = scratch / str(number)
        directory.mkdir()
        preparers.append(Preparer(directory))
    for path in paths or sorted(PROGRAMS.glob("*.txt")):
        programs = read_programs(path)
        reasons: dict[str, str | None] = {}

        def prepare_share(number: int) -> None:
            for program in programs[number::workers]:
                reasons[program.name] = preparers[number].prepare(program, pythons)

        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(prepare_share, range(workers)))
        write_programs(path, [p for p in programs if reasons[p.name] is None])
        for name, reason in reasons.items():
            if reason is not None:
                print(f"{path.stem}: {name} {reason}, so it was left out")
        kept = [program for program in programs if reasons[program.name] is None]
        versions = Counter("{}.{}".format(*p.minimum_python) for p in kept)
        own = sum(program.needs_own_process for program in kept)
        print(
            f"{path.stem}: {len(kept)} programs, {own} need their own process,", end=" "
        )
        print("oldest Python:", dict(sorted(versions.items())), flush=True)
    shutil.rmtree(str(scratch))
    return 0


if __name__ == "__main__":
    sys.exit(main())
