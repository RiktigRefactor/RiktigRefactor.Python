# Updating dependencies

Dependabot updates the .NET tools in `.config/dotnet-tools.json` and the GitHub Actions, and [a workflow](.github/workflows/dependabot-auto-merge.yml) merges its pull requests once every check has passed.
Everything else is updated by hand.

- The tools in `.mise.toml`: change the version, run `mise lock <tool>`, and commit both files.
  Python is `latest`, so it moves only with `mise lock --bump python`.
- `habit-hooks` and `deptry`, in the `habit-hooks` task of `.mise.toml`.
- `mypy`, in the `mypy` task of `.mise.toml`.
- In `.github/workflows`: the Python and Node versions given to `actions/setup-python` and `actions/setup-node`, and `npm@` in `publish.yml`.
  The Python versions of the test matrices are the supported ones, not dependencies.

## Test dependencies

The test dependencies in `pyproject.toml` have no versions, by the owner's decision: each install takes the newest release for its Python, and there is no lock file.
So CI can fail without any change here.
Do not pin them again; the tools that build, lint, and publish stay pinned.

`hatchling`, which builds the package, has no version either.
