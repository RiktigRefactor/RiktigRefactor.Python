def unit(name):
    first = "m"  # ["m"]
    return first + f'{"m"=}'


assert unit("") == """m"m"='m'"""
