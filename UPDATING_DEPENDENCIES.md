# Updating dependencies

Dependabot updates the .NET tools, the .NET SDK, and the GitHub Actions, and its pull requests merge automatically.
Everything else is updated by hand.

- `.mise.toml` tools: change the version, run `mise lock <tool>`, and commit both files.
  Python is `latest`, so it moves only with `mise lock --bump python`.
- `habit-hooks` and `deptry`, in the `habit-hooks` task of `.mise.toml`.
- In `.github/workflows`: the Python and Node versions of the setup actions (not the test matrices, which list supported versions), and `npm@` in `publish.yml`.

## Test dependencies

By the owner's decision, the test dependencies and `hatchling` have no versions and no lock file, so CI can fail without any change here.
Do not pin them; the other build, lint, and publish tools stay pinned.
