# Updating dependencies

Dependabot updates the Python packages that `pyproject.toml` pins, the .NET tools in `.config/dotnet-tools.json`, and the GitHub Actions, and [a workflow](.github/workflows/dependabot-auto-merge.yml) merges its pull requests once every check has passed.
Everything else is updated by hand.

- The tools in `.mise.toml`: change the version, run `mise lock <tool>`, and commit both files.
  Python is `latest`, so it moves only with `mise lock --bump python`.
- `habit-hooks` and `deptry`, in the `habit-hooks` task of `.mise.toml`.
- In `.github/workflows`: the Python and Node versions given to `actions/setup-python` and `actions/setup-node`, and `npm@` in `publish.yml`.
  The Python versions of the test matrices are the supported ones, not dependencies.

## approvaltests

`pyproject.toml` pins the last version of `approvaltests` for each older Python, so only the pin for the newest Python moves.
`dependabot.yml` ignores the versions up to 21.1.3, which keeps Dependabot from raising the older pins to them.
A later release may still be offered for an older pin; close that pull request, and extend the ignored range.

`pytest`, `astunparse`, `tomli`, and `hatchling` have no version, so each install takes the newest one for its Python.
