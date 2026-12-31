# Contributing

See [building and testing](docs/building-and-testing.md).

## Commit messages

Commits use [Arlo's Commit Notation](https://github.com/RefactoringCombos/ArlosCommitNotation).

Uppercase intentions are user-facing (`^ F`, a feature); lowercase ones are not (`. r`, a refactoring).

### Extension intentions

This project adds these [extension intentions](https://github.com/RefactoringCombos/ArlosCommitNotation/blob/main/Extension%20Intentions.md):

| Prefix | Name | Intention |
|---|---|---|
| `t` | Test-only | Change tests, not product code |
| `a` | Auto | Formatting, code generation |
| `e` | Environment | Development setup and tooling, such as CI |

Dependency updates use `^ r` for packages and interpreters, and `. e` for CI actions.
