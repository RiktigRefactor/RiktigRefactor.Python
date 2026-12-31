---
name: pull-requests
description: Use whenever opening a pull request, or writing or changing a pull request's title or description.
---

# Pull Requests

Write for someone who finds the pull request in a year, in a list of titles, and has never worked on this part of the project.

## Default Template

Start with this, but feel free to deviate for each PR as appropriate.

```
PREFIX(category): Summary

# Old behavior

# New behavior

# Important implementation details

# Other viable options that were considered

# How the need/issue was found

# Internal cleanup or safeguarding that was also done

# Still outstanding

```

## Title

Say what is different once it is merged, not what work was done or what prompted it.

- Name feature first, then what it does now.
- Describe the problem as a user would meet it, not how the code detects or solves it.
- Use everyday words.
  Leave out names of internal classes, and terms that the project made up or uses in a special sense.
- Use "Conventional Commits" format, even while the individual commits use RACN
- Leave out the process that found the problem - put that in the description.

| Instead of | Write | Because |
|---|---|---|
| Fixes from code review | Export: keep the time zone of each date | It names the event, not the change |
| Export: normalize via `ZonedInstantMapper` | Export: keep the time zone of each date | It names the mechanism |
| Improve login security | Login: lock the account after 10 wrong passwords | It could fit ten other pull requests |

1. What changes for users, and why, with one small, clear, concrete example. Where appropriate, include both the old behavior and the new behavior.
1. What prompted it, with links: the issue, review, or test pass that the title leaves out.
1. What was checked, and what was not.
1. What is still open/unaddressed.

Explain a project's own term where it first appears, or link to where it is explained.

## Background

- Problem: pull requests were titled after the event that led to them, such as "Adversarial passes of 2026-12-30", which didn't tell later readers what had changed.
- Tried: titles that said what changed, such as "refuse names that strings or the runtime look up".
- Result: better, but still jargon to anyone who didn't know the work, so this skill asks for the user's view and everyday words.
  Whether the skill itself helps is not yet known.
