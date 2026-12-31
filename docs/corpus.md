# The attack corpus

The programs that [adversarial passes](adversarial-pass.md) wrote to break the refactorings, including those that failed, so that the attacks are repeated instead of reinvented.

## Running it

```shell
mise run corpus                                 # all; several minutes, not on Windows
mise run corpus rename-methods hazards          # only these files of programs
mise run corpus --program type_checking_strs    # one program, which it prints
mise run corpus --python 3.7                    # or 3.5
```

`./build-and-test` skips it; CI runs it every night.
Run it before you push a change to what a refactoring accepts or how it edits.

An accepted attack that changes the output, exit code, or exception type, or crashes the tool, must be fixed; `--approve` does not approve it.
Otherwise a verdict that differs from `tests/corpus/verdicts/` must be reviewed: when a refusal becomes accepted, check that there is an argument for why it is safe, then `--approve`.
The directories `3.5` and `3.7` hold only differences from the newest Python, so approve the newest first.

## Format

The programs are in `tests/corpus/programs/`, many in one file:

```text
#### renamed_in_another_file
> rename --file shop.py --at 1:5 --new-name amount
> extract-method --range 2:7-2:14 --new-name fresh
  limitation: a program that reads __name__ sees the new name
--- main.py
import shop
print(shop.total(2).__name__)
--- shop.py
def total(x):
    return x + 1
```

- `>` is one use of a refactoring, without `--workspace`, `--experimental`, and `--file main.py`.
  For `batch`, each request follows on a `>>` line.
  `␤` is a line break in an argument.
- `limitation:` names the [limitation](limitations.md) that lets behavior differ, or for a known bug, its entry in [TODO.md](../TODO.md).
- `(escaped)` after a file name writes its lines as in a bytes literal.
- `: python 3.8` is the oldest Python needed, `: entry FILE` what runs instead of `main.py`, `: flags -O` Python options, and `: own process` a program that sees a fork.

## Adding the attacks of a pass

1. Add the programs, including those that found nothing, to a file in `tests/corpus/programs/`.
1. Run `mise run prepare-corpus FILE` (the name without `.txt`).
1. Run `mise run corpus --approve FILE`, also with `--python 3.7` and `--python 3.5`, and read the verdicts.

Leave out duplicates, others' code, programs that use the network or files outside their directory, and attacks that only the command line, MCP server, or pytest shows (give such a finding its own test).
Every behavior change found also gets a [test case](building-and-testing.md#test-cases).

## New random programs

```shell
mise run random-attacks --minutes 10 --seed 20261227
```

It writes programs of constructs that broke refactorings, attacks them at random places, and shows the smallest one that behaves differently.
CI does this every night.
The same seed repeats the programs, and `--only NUMBER` one of them.
Fix the cause and add the program to the corpus.
When a pass finds a construct that `tests/corpus/random_programs.py` does not write, add it.
