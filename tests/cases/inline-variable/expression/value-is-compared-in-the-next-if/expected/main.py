def kind(text):
    if (len(text)) > 3:
        return "long"
    return "short"


assert (kind("abcd"), kind("abc")) == ("long", "short")
