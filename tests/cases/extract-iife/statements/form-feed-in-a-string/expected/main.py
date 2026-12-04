def page(text):
    def _extracted1(text):
        result = """oneand
two""" + text
        return result
    result = _extracted1(text)
    return result


print(ascii(page("!")))
assert page("!") == "one\x0cand\ntwo!"
