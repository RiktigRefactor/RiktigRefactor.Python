def kind(text):
    length = len(text)  # |length
    if length > 3:
        return "long"
    return "short"


assert (kind("abcd"), kind("abc")) == ("long", "short")
