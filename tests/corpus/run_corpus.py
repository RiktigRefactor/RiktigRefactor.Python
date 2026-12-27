"""Repeats the attacks of earlier adversarial passes; see docs/corpus.md."""

from __future__ import annotations

import argparse
import difflib
import multiprocessing
import os
import sys
import tempfile
import time
import warnings
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from corpus_format import PROGRAMS, Attack, Program, read_programs, text_of_program
from program_runner import (
    ForkingRunner,
    Outcome,
    run_in_its_own_process,
    write_files,
)

VERDICTS = Path(__file__).resolve().parent / "verdicts"
OLDEST_WITH_VERDICTS_OF_ITS_OWN = ((3, 5), (3, 7))
"""Their files hold only the verdicts that differ from those of the newest Python."""
ACCEPTED = "accepted"
MOST_FAILURES_SHOWN = 20


class Result:
    def __init__(self, verdict: str) -> None:
        self.verdict = verdict
        self.failure: str | None = None


class Attacker:
    """Repeats attacks in one directory; make it before anything imports the tool."""

    def __init__(self, scratch: Path) -> None:
        self._workspace = scratch / "workspace"
        self._workspace.mkdir()
        self._forking_runner = ForkingRunner(scratch)

    def attack(self, program: Program) -> list[Result]:
        write_files(self._workspace, program.files)
        before = self._run(program, in_its_own_process=False)
        write_files(self._workspace, program.files)
        from refactorer import Refactorer

        refactorer = Refactorer(self._workspace)
        return [
            self._result(program, attack, refactorer, before)
            for attack in program.attacks
        ]

    def _result(
        self, program: Program, attack: Attack, refactorer, before: Outcome
    ) -> Result:
        verdict, changed = refactorer.refactor(attack)
        result = Result(verdict)
        if changed is None:
            if verdict.startswith("crashed"):
                result.failure = f"the tool {verdict}"
            return result
        files = {**program.files, **changed}
        write_files(self._workspace, files)
        after = self._run(program, in_its_own_process=False)
        if before != after:
            before, after = self._confirmed(program, files)
        if before != after and attack.limitation is None:
            changes = _diff(program.files, changed)
            result.failure = f"{changes}\nbefore: {before}\nafter:  {after}"
        return result

    def _confirmed(
        self, program: Program, files: Mapping[str, bytes]
    ) -> tuple[Outcome, Outcome]:
        write_files(self._workspace, program.files)
        before = self._run(program, in_its_own_process=True)
        write_files(self._workspace, files)
        return before, self._run(program, in_its_own_process=True)

    def _run(self, program: Program, *, in_its_own_process: bool) -> Outcome:
        if in_its_own_process or program.needs_own_process or program.python_flags:
            return run_in_its_own_process(
                self._workspace, program.entry, program.python_flags
            )
        return self._forking_runner.run(self._workspace, program.entry)


def _diff(old: Mapping[str, bytes], new: Mapping[str, bytes]) -> str:
    lines: list[str] = []
    for name, content in new.items():
        texts = [
            text.decode("utf-8", "backslashreplace").splitlines()
            for text in (old.get(name, b""), content)
        ]
        lines += difflib.unified_diff(*texts, name, name, lineterm="", n=2)
    return "\n".join(lines)


_attackers: list[Attacker] = []


def _start_worker(scratch: str) -> None:
    # Compiling a program warns about its code.
    warnings.simplefilter("ignore")
    os.environ["TMPDIR"] = scratch
    _attackers.append(Attacker(Path(tempfile.mkdtemp(dir=scratch))))


def _attack(numbered: tuple[int, Program]) -> tuple[int, list[Result]]:
    number, program = numbered
    return number, _attackers[0].attack(program)


def attack_all(programs: Sequence[Program]) -> list[list[Result]]:
    """The results of the attacks of each program."""
    # Those with the most attacks first, so that no worker is left with a long one at the end.
    numbered = sorted(enumerate(programs), key=lambda pair: -len(pair[1].attacks))
    results: list[list[Result]] = [[] for _ in programs]
    context = multiprocessing.get_context("fork")
    with tempfile.TemporaryDirectory() as scratch, context.Pool(
        initializer=_start_worker, initargs=(scratch,)
    ) as pool:
        for number, of_program in pool.imap_unordered(_attack, numbered):
            results[number] = of_program
    return results


def restart_with_fixed_environment() -> None:
    """The order of a set must be the same in every run, and warnings and encodings those of a plain `python`."""
    fixed = {
        "PYTHONHASHSEED": "0",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    if any(os.environ.get(name) != value for name, value in fixed.items()):
        os.environ.update(fixed)
        os.execv(sys.executable, [sys.executable, *sys.argv])  # noqa: S606


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("only", nargs="*", help="files of programs, by their stem")
    parser.add_argument("--approve", action="store_true", help="write the verdicts")
    parser.add_argument("--verdicts", type=Path, default=VERDICTS, help="another place")
    parser.add_argument("--program", help="repeat only the attacks on this program")
    arguments = parser.parse_args()
    restart_with_fixed_environment()
    started = time.time()
    paths = [
        path
        for path in sorted(PROGRAMS.glob("*.txt"))
        if not arguments.only or path.stem in arguments.only
    ]
    corpus = {path.stem: _programs_for_this_python(path) for path in paths}
    if arguments.program is not None:
        for stem, programs in corpus.items():
            corpus[stem] = [p for p in programs if p.name == arguments.program]
    in_order = [
        (stem, program) for stem, programs in corpus.items() for program in programs
    ]
    results = attack_all([program for _, program in in_order])
    failures = []
    verdicts: dict[str, dict[str, str]] = {stem: {} for stem in corpus}
    for (stem, program), of_program in zip(in_order, results):
        for number, (attack, result) in enumerate(zip(program.attacks, of_program), 1):
            verdicts[stem][f"{program.name} {number}"] = result.verdict
            if result.failure is not None:
                title = f"{stem}: {program.name}\n{attack}"
                failures.append(f"{title}\n{result.failure}")
    counts = Counter(
        ACCEPTED if verdict == ACCEPTED else "refused"
        for of_file in verdicts.values()
        for verdict in of_file.values()
    )
    differences: list[str] = []
    if arguments.program is None:
        for stem in corpus:
            differences += _differences(
                stem, verdicts[stem], arguments.verdicts, approve=arguments.approve
            )
    else:
        print("\n".join(text_of_program(program) for _, program in in_order))
        print(
            "\n".join(
                f"{key}: {v}" for of in verdicts.values() for key, v in of.items()
            )
        )
    report = [
        *(f"BEHAVIOR CHANGED {text}\n" for text in failures[:MOST_FAILURES_SHOWN]),
        *differences[:200],
        "Python {}.{}: {} programs, {} attacks accepted, {} refused; ".format(
            *sys.version_info[:2], len(in_order), counts[ACCEPTED], counts["refused"]
        )
        + f"{len(failures)} changed behavior, {len(differences)} other verdicts; "
        + f"{time.time() - started:.0f} seconds",
    ]
    show("\n".join(report))
    return 1 if failures or differences else 0


def _programs_for_this_python(path: Path) -> list[Program]:
    return [
        program
        for program in read_programs(path)
        if program.minimum_python <= sys.version_info[:2]
    ]


def _differences(
    stem: str, verdicts: Mapping[str, str], directory: Path, *, approve: bool
) -> list[str]:
    """How the verdicts differ from the approved ones, unless they are to be approved."""
    path = directory / f"{stem}.txt"
    approved = _read_verdicts(path)
    version = sys.version_info[:2]
    is_old = version in OLDEST_WITH_VERDICTS_OF_ITS_OWN
    if is_old:
        path = directory / "{}.{}".format(*version) / f"{stem}.txt"
        newest = {key: approved.get(key, "") for key in verdicts}
        approved = {**newest, **_read_verdicts(path)}
    if not approve:
        keys = [*verdicts, *(key for key in approved if key not in verdicts)]
        return [
            f"{stem}: {key}: {approved.get(key)} -> {verdicts.get(key)}"
            for key in keys
            if approved.get(key) != verdicts.get(key)
        ]
    if is_old:
        verdicts = {key: v for key, v in verdicts.items() if v != newest[key]}
    text = "".join(f"{key}: {verdict}\n" for key, verdict in verdicts.items())
    path.parent.mkdir(parents=True, exist_ok=True)
    if text:
        path.write_bytes(text.encode("utf-8"))
    elif path.exists():
        path.unlink()
    return []


def _read_verdicts(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    lines = path.read_bytes().decode("utf-8").splitlines()
    return dict(line.rsplit(": ", 1) for line in lines)


def show(report: str) -> None:
    """Prints it, and puts it in the summary of the GitHub workflow."""
    print(report)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with Path(summary).open("a", encoding="utf-8") as file:
            file.write(f"~~~~text\n{report}\n~~~~\n")


if __name__ == "__main__":
    sys.exit(main())
