def page(text):
    # [
    result = """oneand
two""" + text
    # ]
    return result


assert page("!") == "one\x0cand\ntwo!"
