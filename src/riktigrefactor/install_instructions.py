"""Instructions that let an AI agent install a stub skill that sends it to `riktig-py skill`."""


def install_instructions_from(skill: str) -> str:
    lines = skill.replace("\r\n", "\n").split("\n")
    front_matter_end = lines.index("---", 1)
    front_matter = "\n".join(lines[: front_matter_end + 1])
    return f"""\
# Install the riktig-py skill

1. Ask the user: install it for this directory only, or globally?
1. Install a skill named `riktig-py`, the way you (the AI agent) do it.
   Use everything below the line as its contents.

---

{front_matter}

Run `riktig-py skill` and follow what it prints.
"""
