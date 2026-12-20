def parse(text):
    error = "none"
    # [
    try:
        int(text)
    except ValueError as error:
        print("invalid")
    # ]
    print("parsed")
    return error


print(parse("1"))
try:
    parse("x")
except UnboundLocalError:
    print("the except clause unbound error, after parsed was printed")
assert parse("1") == "none"
