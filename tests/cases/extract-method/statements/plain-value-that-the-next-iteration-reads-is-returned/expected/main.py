def extracted(number, word, results):
    if number > 0:
        word = "positive"
    elif word:
        word += "?"
    results.append(word)
    return word

def words(numbers):
    results = []
    word = ""
    for number in numbers:
        word = extracted(number, word, results)
    return results


assert words([0, 1, 0, 0]) == ["", "positive", "positive?", "positive??"]
