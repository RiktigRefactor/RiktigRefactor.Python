def label(n):
    if not n >= 0:
        # nothing else to say about these
        return "negative"
    result = "natural"
    assert result
    return result


assert [label(-1), label(0)] == ["negative", "natural"]
