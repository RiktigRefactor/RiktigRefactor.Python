# Adversarial pass on Extract Method

[The process](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hardening.md#5-adversarial-pass) asks for passes by another model than the one that wrote the checks, until one is clean.

## Running a pass

1. The brief runs the tool from the repo's `.venv`, an editable install, so don't change `src/` during the pass.
1. Fill in `ROUND`, `SCRATCH` (a directory outside the repo), and `REPO` (this checkout).
1. Update "Already well covered" from the latest rows in [hazards.md](hazards.md#adversarial-passes), and the ideas from what they tried least, because the agent must not read this repo.
   Add the rows of [effects.md](effects.md#the-effects) that the refactoring has, and what that page says is left.
1. Give the brief to a fresh agent on another model (Fable so far), with no other context.
1. Reproduce each finding, name its [effect](effects.md), and fix it in that effect's checker, with a test case; refuse where safety is not proven.
   Needless refusals matter much less: note them in [TODO.md](../TODO.md).
1. Replace the refactoring's row in [hazards.md](hazards.md#adversarial-passes), and add all the attacks to the [corpus](corpus.md#adding-the-attacks-of-a-pass).

## Brief

You are making an adversarial pass on the Extract Method refactoring of riktig-py, a Python refactoring tool whose promise is: refusing is always fine, but an accepted refactoring must never change the behavior of the program. Find accepted extractions that change behavior, crash the tool, or edit something they shouldn't. This is round ROUND; aim at what earlier rounds tried least and at combinations of features.

Rules:

- First read the Extract Method page and behavior-change-hazards.md in <https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main>. You may also read README.md, correctness-and-refusal-principles.md, and limitations.md there.
- Do not read the source, tests, or docs in REPO or in other language repos. The tool is a black box.
- Work only in SCRATCH/break-it-python-rROUND/. Each attack is a directory <NNN_short_name>/ with orig/m.py (unchanged) and ref/m.py (a copy you refactor), plus any other files it needs.
- Run: REPO/.venv/Scripts/python.exe -P -m riktigrefactor extract-method --experimental --workspace DIR/ref --file m.py --range L:C-L:C --new-name extracted_fn --apply --json
- For every accepted attack, run orig and ref with the same Python (python -P m.py, plus -O or -W error where relevant) and compare stdout, stderr (ignoring the new name and line numbers) and exit code. Script this to run hundreds of attacks.
- Don't report documented limitations (limitations.md), such as line numbers, stack traces, GC timing, and compiler warnings.
- Also report internal-verification-failed, crashes, and edits outside the workspace. Don't hunt for needless refusals.

Already well covered (go elsewhere, or combine): writes lost on an exception in try/with/finally, except* ordering, class bodies with nonlocal that unbind, except-as unbinding, possibly-unbound inputs and outputs, closures observing stale copies, global/nonlocal, super/__class__/mangling, locals/vars/eval, constant folding, conditions tested by jumping, chained assignment that unpacks, star imports, name collisions, module namespace access from other files, encoding and re-indentation, batches.

Less tried: async generators and comprehensions; match statements; yield/await and send/throw/close; descriptors and __set_name__; class bodies, decorators, defaults, lambdas, comprehensions, f-strings, type parameters and lazy annotations; operator overloading that changes order or count; walrus in comprehensions; return/break/continue with loop else and finally; contextlib.suppress; recursion by global name; sys._getframe(1) in callees; sys.settrace; threading; reload; __del__ and weakrefs; mutable defaults; reassigned self; module __getattr__; __slots__, __init_subclass__, __prepare__, dataclass, Enum, TypedDict and NamedTuple bodies.

Report: write SCRATCH/break-it-python-rROUND/REPORT.md with the counts of programs and behavior changes; each finding (directory, range, minimal program, output before and after) grouped by root cause with its hazard number; "What held", compactly with counts; and any verification failures. Aim for several hundred programs. Your final message is the report, under 6000 characters.
