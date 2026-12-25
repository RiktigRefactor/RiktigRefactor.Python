def extracted():
    left = "ahead"
    right = "behind"
    result = left + "-" + right
    return result

def describe(first, second):
    left = ""
    right = ""
    result = left + right
    if first > second:
        result = extracted()
    return result


assert [describe(1, 0), describe(0, 1)] == ["ahead-behind", ""]
