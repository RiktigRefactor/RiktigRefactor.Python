def shout(
    text: (  # |text
        # What to say
        str
    )="é",
):
    return text.upper()


assert shout() == "É"
