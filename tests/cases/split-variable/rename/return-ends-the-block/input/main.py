def label(number):
    result = ""
    if number == 0:
        result = "zero"  # |result
        return result
    result += "many"
    return result


assert [label(0), label(2)] == ["zero", "many"]
