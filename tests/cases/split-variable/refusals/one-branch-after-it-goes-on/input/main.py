def label(number):
    result = "many"
    if number < 2:
        result = "few"  # |result
        if number == 1:
            return result + "!"
    return result


assert [label(1), label(0), label(2)] == ["few!", "few", "many"]
