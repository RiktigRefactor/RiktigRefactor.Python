def shout(
    text: (
        # What to say
        "str | None"
    )="é",
):
    return text.upper()


assert shout() == "É"
