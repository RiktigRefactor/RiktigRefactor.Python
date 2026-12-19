NOTE = """first line
# not a comment"""
def total_of(prices):
    return sum(prices)

def total(prices):
    return total_of(prices)


assert total([1, 2]) == 3
assert NOTE == "first line\n# not a comment"
