def first_error(text):
    error = "none"
    try:
        int(text)
    except ValueError as error:
        pass
    return error


def first_errors(texts):
    results = []
    for text in texts:
        try:
            result = first_error(text)  # |first_error
        except UnboundLocalError:
            result = "unbound"
        results.append(result)
    return results


assert first_errors(["1", "x"]) == ["none", "unbound"]
