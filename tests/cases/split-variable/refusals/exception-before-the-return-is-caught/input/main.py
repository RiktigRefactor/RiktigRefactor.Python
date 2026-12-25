def label(number):
    result = "start"
    try:
        if number < 2:
            result = "few"  # |result
            return result + str(1 // number)
    except ZeroDivisionError:
        pass
    return result


assert [label(1), label(0), label(2)] == ["few1", "few", "start"]
