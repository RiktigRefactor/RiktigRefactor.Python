NOTE = """first line
# not a comment"""
def total(prices):
    return sum(prices)  # [sum(prices)]


assert total([1, 2]) == 3
assert NOTE == "first line\n# not a comment"
