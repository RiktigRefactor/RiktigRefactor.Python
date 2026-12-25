def parse(text):
    try:
        number = int(text)
    except ValueError:
        number = 0
    return number


def total(texts):
    result = 0
    for item in texts:
        text = item
        try:
            number = int(text)
        except ValueError:
            number = 0
        number_of_text = number
        result += number_of_text
    return result


assert total(["1", "x", "3"]) == 4
