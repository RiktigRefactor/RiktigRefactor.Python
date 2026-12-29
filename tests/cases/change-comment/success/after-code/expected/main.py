def widest(rows):
    # get the rows
    # and sort them

    # sort rows by length
    ordered = sorted(rows, key=len)
    return ordered[-1]  # The longest.


assert widest(["a", "abc", "ab"]) == "abc"
