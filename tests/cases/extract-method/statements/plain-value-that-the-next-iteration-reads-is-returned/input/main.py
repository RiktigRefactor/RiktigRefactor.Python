def words(numbers):
    results = []
    word = ""
    for number in numbers:
        # [
        if number > 0:
            word = "positive"
        elif word:
            word += "?"
        results.append(word)
        # ]
    return results


assert words([0, 1, 0, 0]) == ["", "positive", "positive?", "positive??"]
