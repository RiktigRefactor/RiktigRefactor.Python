def next_number(number):
    return number + 1

def show(number):
    return "😀", next_number(number)


assert show(1) == ("😀", 2)
