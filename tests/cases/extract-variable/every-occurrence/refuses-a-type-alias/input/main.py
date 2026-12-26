def aliases(items):
    seen = []
    alias = None
    for item in items:
        if alias:
            seen.append(alias.__value__)
        seen.append(item)  # [item]
        type Alias = item
        alias = Alias
    return seen


assert aliases([int, str]) == [int, str, str]
