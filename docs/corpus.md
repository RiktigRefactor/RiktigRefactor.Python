# The attack corpus

The corpus keeps the programs that [adversarial passes](adversarial-pass.md) wrote to break the refactorings, including the ones that failed to.
What a refactoring handles today can break when a rule is relaxed or a check is rewritten, so the attacks are repeated instead of being invented again.

## Running it

```shell
mise run corpus
```

It takes several minutes, so `./build-and-test` skips it; CI runs it every night with the newest Python, 3.7, and the copy for 3.5.
Run it before you push a change to what a refactoring accepts or how it edits.
It needs `fork`, so it does not run on Windows.

```shell
mise run corpus rename-methods hazards          # only these files of programs
mise run corpus --program type_checking_strs    # one program, which it prints
mise run corpus --python 3.7                    # or 3.5; `mise run quick-check` says where it comes from
```

Each program runs before and after each attack on it:

- An accepted attack after which the program prints something else, or ends with another exit code or type of exception, fails.
  So does an attack that crashes the tool.
  Fix the refactoring; `--approve` does not approve it.
- Otherwise the verdicts are compared with `tests/corpus/verdicts/`: `accepted`, or the codes of the refusal.
  A difference is not always a bug, but it must be reviewed.
  When a refusal becomes accepted, check that there is an argument for why it is safe; when it is right, run it with `--approve`.
  The directories `3.5` and `3.7` hold only the verdicts that differ from those of the newest Python, so approve the newest first.

To be fast, each worker process forks a new process for each run from one that has started Python already, and reads a program's workspace once for all attacks on it.
A difference counts only when it is there in processes of their own, too.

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

- `#### NAME` starts a program.
- `> COMMAND` is one use of a refactoring, as on the command line, without `--workspace`, `--experimental`, and `--file main.py`.
  For `batch`, each request follows on a line that starts with `>>`.
  `␤` stands for a line break in an argument.
- `limitation:` after an attack says which documented [limitation](limitations.md) lets the program behave differently.
  For a known bug, it names the bug in [TODO.md](../TODO.md); fixing the bug then shows as another verdict.
- `--- FILE` starts a file.
  With `(escaped)` after its name, its lines are written as in a bytes literal, for other line endings, encodings, or a last line without an end.
- `: python 3.8` is the oldest Python that the program needs, `: entry FILE` what runs instead of `main.py`, `: flags -O` options for Python, and `: own process` marks a program that sees the difference between a fork and a new process.

## Adding the attacks of a pass

1. Write the programs and attacks in this format to a file in `tests/corpus/programs/`, or add them to the end of one that is about the same.
   Include those that found nothing.
2. Run `mise run prepare-corpus FILE`, with the file's name without `.txt`.
   It writes the `: python` and `: own process` lines, and leaves out programs that do something else each time or do not end.
3. Run `mise run corpus --approve FILE`, then with `--python 3.7` and `--python 3.5`, and read the verdicts.

Leave out:

- Programs that repeat another one exactly.
- Copies of other people's code, whose licenses would come along.
- Programs that use the network, or files outside their directory.
- Attacks that only the command line, the MCP server, or pytest shows.
  When one finds something, it gets a test of its own.

Every behavior change that a pass finds also gets a [test case](building-and-testing.md#test-cases) of its own, which explains the hazard and runs on every build.

## New random programs

```shell
mise run random-attacks --minutes 10 --seed 20261227
```

It writes programs of the constructs that broke the refactorings in the passes, such as closures, `finally`, generators, `except ... as`, and classes that hand themselves out, and attacks each at random places, until the time is up.
Every night CI does this for 30 minutes, with the date as the seed.
When a program behaves differently, the run fails, and its summary shows the program in the format above, the change, and what the program did before and after.
The program is made as small as possible first, and with several, the smallest is first.
The same seed gives the same programs in the same order, and `--only NUMBER` repeats one of them.

Fix the cause, and add the small program to the corpus.
`tests/corpus/random_programs.py` makes the programs: when a pass breaks a refactoring with a construct that it does not write, add the construct.
