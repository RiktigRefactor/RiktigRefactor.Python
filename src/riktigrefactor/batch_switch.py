"""The one switch for batch mode, which is off until actions that affect each other are handled reliably.

It is off for users: the `batch` command, the MCP tool, `run_batch`, and the explanations of its codes. The tests of
batch.py call `run_actions_together`, which works either way. What is missing is in the specification's TODO.md.
"""

BATCH_IS_ON = False

BATCH_IS_OFF_MESSAGE = (
    "batch is switched off for now: run the refactorings one at a time."
    " Nothing was changed."
)
