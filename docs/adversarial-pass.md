# Adversarial pass on Extract Method

The [process](https://github.com/RiktigRefactor/riktigrefactor.spec/blob/main/hardening.md#5-adversarial-pass) asks for passes by a different model than the one that wrote the checks, repeated until one is clean.
Each pass is recorded in [hazards.md](hazards.md#adversarial-passes).

## Running a pass

1. The brief runs the tool from the repo's `.venv`, an editable install, so don't change `src/` while the pass runs.
2. Fill in the placeholders in the brief below: `ROUND` is the round, `SCRATCH` a directory outside the repo.
3. Update "Already well covered" from the "What held" of the latest rows in [hazards.md](hazards.md#adversarial-passes), and the ideas from what they tried least; the agent must not read this repo, so the brief carries that summary.
   Add the rows of the table in [effects.md](effects.md#the-effects) that the refactoring has, with their observers, and what that page says is left: an attacker who knows the assumptions attacks them, instead of finding them again.
4. Give the brief to a fresh agent on another model than the one that wrote the checks (Fable so far), with no other context.
5. Reproduce each finding, and name its [effect](effects.md): what the refactoring did to the program that something could see.
   Fix it in the checker of that effect, with a case, so that every refactoring with the effect has the fix; a check for the one program that was found is not a fix.
   Where "nothing else can see this" has no proof, refuse.
   Add a row to [hazards.md](hazards.md#adversarial-passes) with what was found, by effect, and what held.
   The pass is for accepted refactorings that change behavior, which must be refused or done differently; needless refusals matter much less, so note any it reports in [TODO.md](../TODO.md) but do not spend the round on them.
6. Add its attacks to the [corpus](corpus.md#adding-the-attacks-of-a-pass), including those that found nothing.
   A pass is not finished until they are there.

## Brief

You are making an adversarial pass on the Extract Method refactoring of riktig-py, a Python refactoring tool whose promise is: refusing is always fine, but an accepted refactoring must never change the behavior of the program. Your job is to find accepted extractions that change behavior (or crash the tool, or edit something they shouldn't). This is round ROUND; earlier rounds were thorough, so aim at what they tried least and at combinations of features.

## Rules

- You may read the specification: C:/Code/RiktigRefactor/RiktigRefactor.Spec (README.md, correctness-and-refusal-principles.md, behavior-change-hazards.md, limitations.md, and the Extract Method page under refactorings/ or similar). Read the Extract Method page and behavior-change-hazards.md first.
- You must NOT read the tool's source, tests, or docs: nothing under C:/Code/RiktigRefactor/RiktigRefactor.Python (except running it), and no other language repo's source either. Treat the tool as a black box.
- Work only in SCRATCH/break-it-python-rROUND/ . Each attack is a directory <NNN_short_name>/ with orig/m.py (keep unchanged) and ref/m.py (a copy you refactor). More files are fine when the attack needs them.
- Run the tool like this (Git Bash):
  C:/Code/RiktigRefactor/RiktigRefactor.Python/.venv/Scripts/python.exe -P -m riktigrefactor extract-method --experimental --workspace DIR/ref --file m.py --range L:C-L:C --new-name extracted_fn --apply --json
  Lines and columns are 1-based; run with --help for more. Exit 0 with edits = accepted; a refusal reports a code.
- For every accepted attack, run orig and ref with the same Python (python -P m.py from each directory, plus python -O or -W error where relevant) and compare stdout, stderr (modulo the new function's name and line numbers in tracebacks) and exit code. Use small programs that print what they observe. Script the loop so you can run hundreds of attacks.
- What counts as behavior and what doesn't is in correctness-and-refusal-principles.md and limitations.md (e.g. line numbers, stack traces, __qualname__ of things defined in the selection, GC timing, and compiler warnings are documented limitations: don't report those).
- Also report: internal-verification-failed results (a missing precondition), crashes, edits outside the workspace.
- Spend your effort on accepted refactorings that change behavior; those are what matter. Do not hunt for needless refusals: a refusal is always acceptable. Mention one only if it is striking, in a line.

## Already well covered by earlier rounds (go elsewhere, or combine)

Writes lost on an exception in try/with/finally (~200 shapes), except* clause ordering, class bodies with nonlocal that unbind, except-as unbinding in finally, possibly-unbound inputs and outputs in all control-flow forms, closures/cells/generators/lambdas observing stale copies, global/nonlocal, super/__class__/name mangling, locals/vars/dir/eval/exec, constant folding and identity of constants, conditions tested by jumping (a and b in if/while), chained assignment that unpacks, star imports, dunder imports from modules, the new name colliding (builtins, keywords, pytest/unittest names), module namespace access from other files, text/encoding/line endings/re-indentation, batches.
Ideas less tried: async generators and async comprehensions with the selection inside; match statements (capture patterns binding in the selection, guards, class patterns calling __match_args__ lookups); generators: selection containing yield/yield from/await (should be refused or correct), send/throw/close interacting with the moved code; descriptors and __set_name__ in class bodies; selections inside class bodies, decorators, default arguments, lambda bodies, comprehensions, f-string replacement fields, type parameter lists and annotations evaluated lazily (3.14 annotationlib); operator overloading where moving an expression changes evaluation order or the number of evaluations (augmented assignment, __iadd__ returning another object, __index__, __hash__, __eq__); walrus inside comprehensions binding to the enclosing scope; the return value: selections that end in return/raise/break/continue in loops with else; try/finally with return in finally; contextlib suppress; recursion where the function refers to itself by global name; functions that inspect their own frames via sys._getframe(1) in callees (documented?), sys.settrace / profile hooks; threading; reload; __del__; weakref callbacks; mutation of default arguments; methods whose self is reassigned; staticmethod/classmethod; selections at module level vs in functions vs in methods; module __getattr__; __slots__; __init_subclass__; metaclass __prepare__ namespaces; dataclass fields; Enum bodies; TypedDict/NamedTuple class bodies.

## Report

Write SCRATCH/break-it-python-rROUND/REPORT.md: a title line with the count of programs and of behavior changes; then each finding with its directory, the exact range, the minimal program, what was accepted, and output before vs after, grouped by root cause, with the hazard number from the spec's behavior-change-hazards.md; then "What held" (a compact list of what you tried that kept behavior or was refused, with rough counts); then internal-verification-failed results, and at most a few lines on striking needless refusals. Your final message should be the report text (keep it under about 6000 characters; the file can be longer). Aim for several hundred programs.
