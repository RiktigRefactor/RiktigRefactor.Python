"""Attacks new random programs until the time is up; see docs/corpus.md."""

from __future__ import annotations

import argparse
import ast
import itertools
import multiprocessing
import re
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Iterator

from corpus_format import Attack, Program, text_of_program
from random_programs import random_program
from run_corpus import (
    ACCEPTED,
    Attacker,
    _attackers,
    _start_worker,
    restart_with_fixed_environment,
    show,
)

MOST_FAILURES = 10
SECONDS_TO_SHRINK = 120
_POSITION = re.compile(r"(\d+):(\d+)")


class Failure:
    def __init__(self, program: Program, description: str) -> None:
        self.program = program
        self.description = description

    @property
    def size(self) -> int:
        return sum(map(len, self.program.files.values()))


def _attack_random(seed: str) -> tuple[Counter, Failure | None]:
    """Counts verdicts by refactoring; at most one failure for each program, made small."""
    attacker = _attackers[0]
    program = random_program(seed)
    counts: Counter = Counter()
    failed = None
    for attack, result in zip(program.attacks, attacker.attack(program)):
        verdict = ACCEPTED if result.verdict == ACCEPTED else "refused"
        counts[attack.arguments[0], verdict] += 1
        if result.failure is not None and failed is None:
            failed = _with_one_attack(program, program.files, attack.arguments)
    return counts, failed and _shrunk(failed, attacker)


def _with_one_attack(
    like: Program, files: dict[str, bytes], arguments: list[str]
) -> Program:
    program = Program(like.name)
    program.files = files
    program.attacks = [Attack(arguments)]
    return program


def _shrunk(program: Program, attacker: Attacker) -> Failure:
    """The program with every statement gone that it can fail without."""
    [result] = attacker.attack(program)
    smallest = Failure(program, result.failure or "It did not fail again.")
    stop_at = time.time() + SECONDS_TO_SHRINK
    is_smaller = True
    while is_smaller:
        is_smaller = False
        for candidate in _smaller_programs(smallest.program):
            if time.time() > stop_at:
                return smallest
            [result] = attacker.attack(candidate)
            if result.failure is not None:
                smallest = Failure(candidate, result.failure)
                is_smaller = True
                break
    return smallest


def _smaller_programs(program: Program) -> Iterator[Program]:
    """The largest pieces go first."""
    arguments = program.attacks[0].arguments
    attacked = arguments[2] if "--file" in arguments else "main.py"
    for name, content in program.files.items():
        lines = content.decode().split("\n")
        tree = ast.parse(content)
        for first, last, replacement in _pieces(tree, lines):
            new_arguments = arguments
            if name == attacked:
                moved = _arguments_after(arguments, first, last, replacement, lines)
                if moved is None:
                    continue
                new_arguments = moved
            text = "\n".join([*lines[: first - 1], *replacement, *lines[last:]])
            try:
                compile(text, name, "exec")
            except SyntaxError:
                continue
            files = {**program.files, name: text.encode()}
            yield _with_one_attack(program, files, new_arguments)


def _pieces(tree: ast.Module, lines: list[str]) -> list[tuple[int, int, list[str]]]:
    """The first and last line of a statement, and the lines that can take its place."""
    is_blank = [line.strip() == "" for line in lines[:-1]]
    pieces: list[tuple[int, int, list[str]]] = []
    for first, blank in enumerate(is_blank, 1):
        if blank and not (first > 1 and is_blank[first - 2]):
            length = [*is_blank[first - 1 :], False].index(False)
            pieces.append((first, first + length - 1, []))
    for node in ast.walk(tree):
        if not isinstance(node, ast.stmt):
            continue
        decorators = getattr(node, "decorator_list", [])
        first = min([node.lineno, *(decorator.lineno for decorator in decorators)])
        last = node.end_lineno or first
        margin = " " * node.col_offset
        pieces.append((first, last, []))
        if not isinstance(node, ast.Pass):
            pieces.append((first, last, [margin + "pass"]))
        body = getattr(node, "body", None)
        is_block = not isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.Match))
        if is_block and isinstance(body, list) and body[0].lineno > first:
            inner = lines[body[0].lineno - 1 : body[-1].end_lineno]
            pieces.append((first, last, [line[4:] for line in inner]))
    return sorted(pieces, key=lambda piece: piece[0] - piece[1] + len(piece[2]))


def _arguments_after(
    arguments: list[str],
    first: int,
    last: int,
    replacement: list[str],
    lines: list[str],
) -> list[str] | None:
    """The attack on the same code in the smaller program; None when a piece of that code goes away."""
    inner_first = None
    if len(replacement) > 0 and replacement[0].strip() != "pass":
        inner_first = next(
            number
            for number in range(first, last + 1)
            if [line[4:] for line in lines[number - 1 : number - 1 + len(replacement)]]
            == replacement
        )

    def moved(match: re.Match[str]) -> str:
        line, column = int(match.group(1)), int(match.group(2))
        if line > last:
            line -= last - first + 1 - len(replacement)
        elif line >= first:
            if inner_first is None or not 0 <= line - inner_first < len(replacement):
                raise LookupError
            line += first - inner_first
            column -= 4
        return f"{line}:{column}"

    index = 1 + next(i for i, a in enumerate(arguments) if a in {"--at", "--range"})
    try:
        location = _POSITION.sub(moved, arguments[index])
    except LookupError:
        return None
    return [*arguments[:index], location, *arguments[index + 1 :]]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", default=time.strftime("%Y%m%d", time.gmtime()))
    parser.add_argument("--minutes", type=float, default=2)
    parser.add_argument("--only", help="repeat one program, by its number")
    arguments = parser.parse_args()
    restart_with_fixed_environment()
    print(f"Seed: {arguments.seed}", flush=True)
    stop_at = time.time() + arguments.minutes * 60

    def seeds() -> Iterator[str]:
        for number in itertools.count():
            if time.time() > stop_at:
                return
            yield f"{arguments.seed}-{number}"

    given = [f"{arguments.seed}-{arguments.only}"] if arguments.only else seeds()
    counts: Counter = Counter()
    failures: list[Failure] = []
    programs = 0
    context = multiprocessing.get_context("fork")
    with tempfile.TemporaryDirectory() as scratch, context.Pool(
        initializer=_start_worker, initargs=(scratch,)
    ) as pool:
        for counted, failure in _in_turn(pool, given):
            programs += 1
            counts += counted
            if failure is not None:
                failures.append(failure)
                print(f"{failure.program.name} failed", flush=True)
            if len(failures) >= MOST_FAILURES:
                break
    failures.sort(key=lambda failure: failure.size)
    accepted = sum(n for (_, verdict), n in counts.items() if verdict == ACCEPTED)
    by_refactoring = ", ".join(
        f"{name} {n}"
        for (name, verdict), n in counts.most_common()
        if verdict == ACCEPTED
    )
    report = [
        *(
            f"BEHAVIOR CHANGED\n{text_of_program(failure.program)}\n{failure.description}\n"
            for failure in failures
        ),
        f"Accepted: {by_refactoring}",
        f"Seed {arguments.seed}: {programs} programs, {accepted} attacks accepted, "
        f"{sum(counts.values()) - accepted} refused; {len(failures)} programs failed"
        + (", the smallest first" if failures else ""),
    ]
    show("\n".join(report))
    return 1 if failures else 0


def _in_turn(pool, seeds) -> Iterator[tuple[Counter, Failure | None]]:
    """Asks for a program only when a worker is nearly free, so that the time limit holds."""
    waiting = []
    for seed in seeds:
        waiting.append(pool.apply_async(_attack_random, (seed,)))
        if len(waiting) > 2 * (multiprocessing.cpu_count() or 1):
            yield waiting.pop(0).get()
    for answer in waiting:
        yield answer.get()


if __name__ == "__main__":
    sys.exit(main())
