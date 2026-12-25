---
name: continuous-integration
description: Use whenever setting up a source project, adding or editing CI (e.g. GitHub Actions workflows or other pipelines), or noticing that a source project has no CI. Every source project should have CI.
---

# Continuous Integration

Every source project should have CI.
A "source project" is any repo with code to build or test.

If a source project has no CI, point out that it's missing.

## What CI runs

CI runs the same build-and-test script that developers run locally (see the developer-experience skill).
Keep the CI configuration thin.
Put any real logic in the script, not in the CI configuration, so it can be run and debugged locally.

## When it runs

- On every push.
- On every pull request.
- On user trigger (workflow_dispatch)
- On a schedule (e.g., nightly) to catch external/environmental issues.
    - Avoid peak times

## Where it runs

- Use the CI system built into the repo's host (e.g. GitHub Actions for a GitHub repo).
- CI starts from a clean machine, so it checks the developer-experience goal that a fresh clone builds and tests with no extra setup.
    - Where appropriate, use `ubuntu-slim` and let our configuration handle installing any additional dependencies.
    - A job on `ubuntu-slim` is cancelled after 15 minutes.
      If a job may take longer, use `ubuntu-latest` and add a comment saying why.
- If CI needs a setup step that a developer wouldn't, ask whether build-and-test should handle it instead.
- If the project is meant to work on more than one OS, run CI on each of them.

## Other workflows

- Run formatting and mdsnippets and commit
- Release
- Check markdown links:
    When setting it up, run it 10 times to make sure it is stable.
    ```yaml
      - uses: lycheeverse/lychee-action@e7477775783ea5526144ba13e8db5eec57747ce8 # v2.9.0
        with:
          args: --no-progress --root-dir "${{ github.workspace }}" --include-fragments --hidden '**/*.md'
          fail: true
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
    ```

## Style

Where two workflows have a significant chunk in common, consider making a shared sub-workflow. Name it with an `_` underscore prefix, to show that it's not meant to be an entry point.

The file name and workflow name should match (e.g. `Build and Test` -> `build_and_test.yml`).

## Background

- Problem: link check CI was failing due to flakiness, and it was unclear whether it was configured right.
- Tried: running new link check CI 10 times.
- Result: 10 of 10 manual runs passed after tidying the token and runner config.
- Problem: the C++ Build and Test job on `ubuntu-slim` was cancelled at the 15-minute limit on every run.
- Tried: moving it to `ubuntu-latest`.
- Result: it passed in under 7 minutes.
