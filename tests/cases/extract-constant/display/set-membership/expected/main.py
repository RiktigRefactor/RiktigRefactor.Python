VOWELS = {"a", "e", "i", "o", "u"}


def is_vowel(letter):
    return letter in VOWELS


def is_consonant(letter):
    return letter not in VOWELS


assert is_vowel("e")
assert is_consonant("t")
assert not is_consonant("o")
