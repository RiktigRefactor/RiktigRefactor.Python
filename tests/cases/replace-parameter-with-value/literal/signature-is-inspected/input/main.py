import inspect


def tag(text, marker):  # |marker
    return marker + text


assert tag("a", "*") == "*a"
assert inspect.signature(tag).return_annotation is inspect.Signature.empty
