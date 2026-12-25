def label(number):
    result = "many"
    if number < 2:
        few = "few"
        if number == 1:
            return few + "!"
        else:
            raise ValueError(few)
    return result


assert [label(1), label(2)] == ["few!", "many"]
