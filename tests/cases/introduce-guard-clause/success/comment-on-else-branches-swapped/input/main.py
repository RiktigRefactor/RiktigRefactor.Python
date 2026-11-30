def label(n):
    if n >= 0:  # |if
        result = "natural"
        assert result
    else:  # nothing else to say about these
        return "negative"
    return result


assert [label(-1), label(0)] == ["negative", "natural"]
