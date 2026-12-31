---
name: safeguarding
description: Use after fixing any surprise, such as a bug, a broken build, a failed deployment, or a wrong claim in the docs, and whenever asked to safeguard. Covers finding what let the problem happen and making one small change so that kind of problem is less likely.
---

# Safeguarding

Fixing a problem removes one instance; **Safeguarding** makes the whole kind of problem less likely or less impactful or less expensive.

Each safeguarding produces a *small* improvement. A repeat of an earlier surprise gets its own safeguarding, with another small improvement.

## When

After every bug or production issue or near miss.

1. Fix the immediate problem first.
1. Then safeguard, before moving on to other non-urgent work.
1. Always suggest it; skipping it is a valid choice.

## Process

1. Describe the surprise in a sentence or two.
1. Ask what let it happen, why it wasn't noticed sooner, and what made it hard to fix.
   Look for conditions in the code, tools, and processes, not for a person or agent to blame. 
1. Brainstorm a lot of candidate safeguards, each small.
1. Choose 1-3 safeguards that seem most viable. If it takes longer than expected, either pick a tiny slice to do instead or drop it for now.

The whole process should take between a few minutes and an hour, scaled to the impact (severity) of the issue.

## A good safeguard

- Aims at partial improvement, around 15% less likely, rather than complete prevention.
- Addresses the kind of problem, not only the instance.
- Makes success easier, or failure detection easier, or failure recovery easier, or impact smaller.
- Works without anyone having to remember it. Our system, tools, and processes should work well for junior engineers and small agent models.

Prefer, in this order:

1. Change the design so the mistake can't be made, for example with a type that rejects bad values.
1. Automate a check or a step.
1. Write it down where it will be read at the moment it matters, such as a checklist or an agent's instructions.

Saying "be more careful" is not a safeguard.

## Examples

A bug came from comparing case-insensitive identifiers as plain strings.

| Candidate                                              | Good safeguard?         |
| ------------------------------------------------------ | ----------------------- |
| Give one identifier its own type with its own equality | Yes                     |
| Add a static analysis check for the comparison         | Yes                     |
| Only add a test for this bug                           | No: covers one instance |
| Add a backlog item to refactor later                   | No: changes nothing     |
| Give every string identifier its own type at once      | No: too big             |
| Remind developers about case sensitivity               | No: relies on memory    |

