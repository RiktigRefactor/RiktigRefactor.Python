def page(text):
    # [
    result = """oneand
two""" + text
    # ]
    return result


print(ascii(page("!")))
assert page("!") == "one\x0cand\ntwo!"
