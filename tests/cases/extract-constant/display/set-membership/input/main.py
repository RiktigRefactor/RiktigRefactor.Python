def is_vowel(letter):
    return letter in {"a", "e", "i", "o", "u"}  # [{"a", "e", "i", "o", "u"}]


def is_consonant(letter):
    return letter not in {"a", "e", "i", "o", "u"}


assert is_vowel("e")
assert is_consonant("t")
assert not is_consonant("o")
