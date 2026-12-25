def label(number):
    result = ""
    if number == 0:
        zero = "zero"
        return zero
    result += "many"
    return result


assert [label(0), label(2)] == ["zero", "many"]
