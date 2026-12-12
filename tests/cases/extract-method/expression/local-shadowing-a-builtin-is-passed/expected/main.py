def extracted(words, len):
    return max(words, key=len)

def first_by_key(words):
    len = lambda word: -ord(word[0])
    return extracted(words, len)


assert first_by_key(["b", "a", "c"]) == "a"
