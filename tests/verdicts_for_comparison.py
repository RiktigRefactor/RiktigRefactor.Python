"""PROTOTYPE: writes what the tool answers for every test case, or every attack of the corpus, to compare two runs.

Usage: python tests/verdicts_for_comparison.py cases|corpus <output> <version of the target> <part>/<parts>
"""

from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "corpus" if sys.argv[1:2] == ["corpus"] else HERE))
# test_cases.py only needs it to define its tests, and an old Python may not have it.
sys.modules["pytest"] = mock.MagicMock()

if sys.argv[1:2] != ["corpus"]:
    import test_cases

from riktigrefactor import cli  # noqa: E402
from riktigrefactor.batch import parse_actions, run_actions_together  # noqa: E402
from riktigrefactor.protocol import RefusalError, Refused  # noqa: E402
from riktigrefactor.workspace import Workspace  # noqa: E402


def in_a_deep_stack(answer):
    answers = []

    def run():
        try:
            answers.append(answer())
        except RefusalError as error:
            answers.append({"verdict": error.code, "message": error.message})
        except (Exception, SystemExit) as error:
            answers.append({"verdict": f"crashed: {type(error).__name__}: {error}"})
        return 0

    cli._with_a_deep_stack(run)
    return answers[0]


def said_by(result, workspace):
    if isinstance(result, Refused):
        reasons = [reason.to_json() for reason in result.reasons]
        codes = " ".join(reason.code for reason in result.reasons)
        return {"verdict": codes, "message": reasons}
    return {
        "verdict": "accepted",
        "message": [warning.to_json() for warning in result.warnings],
        "files": workspace.apply_edits(result.edits),
    }


def fits(metadata, target):
    def number(name, default):
        major, minor = metadata.get(name, default).split(".")
        return int(major), int(minor)

    return (
        number("minimumPythonVersion", "3.0")
        <= target
        <= number("maximumPythonVersion", "3.99")
    )


def cases(target, scratch):
    for directory in test_cases.discover_cases():
        text = (directory / "case.json").read_text(encoding="utf-8")
        metadata = json.loads(text)
        if fits(metadata, target):
            yield (
                test_cases.case_id(directory),
                answer_for_case(directory, metadata, scratch),
            )


def answer_for_case(directory, metadata, scratch):
    def answer():
        files = test_cases.read_tree(directory / "input")
        name = directory.relative_to(test_cases.CASES_ROOT).parts[0]
        if name == test_cases.BATCH:
            test_cases.write_tree(scratch, files)
            workspace = Workspace.load(scratch)
            text = (directory / "actions.jsonl").read_text(encoding="utf-8")
            batch = run_actions_together(
                parse_actions(text, workspace), workspace, allow_experimental=True
            )
            each = [said_by(action.result, workspace) for action in batch.actions]
            return {
                "verdict": f"{batch.status} " + " ".join(a["verdict"] for a in each),
                "files": workspace.apply_edits(batch.edits),
            }
        unmarked, file, selection = test_cases.strip_markers_from_files(
            files, metadata.get("selectionPattern")
        )
        _, labeled = test_cases.strip_all_markers_from_files(files)
        test_cases.write_tree(scratch, unmarked)
        workspace = Workspace.load(scratch)
        refactoring = test_cases.REFACTORINGS[name]
        options = dict(metadata.get("options", {}))
        options.update(labeled)
        request = refactoring.make_request(file, selection, options)
        return said_by(refactoring.run(request, workspace), workspace)

    return lambda: in_a_deep_stack(answer)


def corpus(target, scratch):
    from corpus_format import PROGRAMS, read_programs
    from program_runner import write_files
    from refactorer import Refactorer

    scratch.mkdir()
    for path in sorted(PROGRAMS.glob("*.txt")):
        for program in read_programs(path):
            if program.minimum_python > target:
                continue

            def answer(program=program):
                write_files(scratch, program.files)
                refactorer = Refactorer(scratch)
                answers = []
                for attack in program.attacks:
                    verdict, changed = refactorer.refactor(attack)
                    texts = {
                        name: content.decode("latin-1")
                        for name, content in (changed or {}).items()
                    }
                    answers.append({"verdict": verdict, "files": texts})
                return answers

            yield f"{path.stem}: {program.name}", answer


def main():
    kind, output, version, part = sys.argv[1:]
    major, minor = version.split(".")
    number, parts = map(int, part.split("/"))
    found = {}
    started = time.time()
    with tempfile.TemporaryDirectory() as temporary:
        # The root is in messages, so it has the same name in every run.
        scratch = Path(temporary, "program")
        everything = {"cases": cases, "corpus": corpus}[kind](
            (int(major), int(minor)), scratch
        )
        for index, (name, answer) in enumerate(everything):
            if index % parts != number:
                continue
            answers = answer()
            for place, one in enumerate(
                answers if isinstance(answers, list) else [answers], 1
            ):
                key = f"{name} {place}" if kind == "corpus" else name
                text = json.dumps(one).replace(json.dumps(temporary)[1:-1], "<scratch>")
                found[key] = json.loads(text)
    Path(output).write_text(json.dumps(found, indent=1))
    print(f"{len(found)} in {time.time() - started:.1f} s")


if __name__ == "__main__":
    main()
