SEPARATOR = "-"


def slug(text):
    cleaned = [ch.lower() if ch.isalnum() else SEPARATOR for ch in text]
    größe = len(cleaned)
    return "".join(cleaned)[:größe].strip(SEPARATOR)


def pad(text, width, fill="."):
    missing = width - len(text)
    if missing <= 0:
        return text
    return text + fill * missing
