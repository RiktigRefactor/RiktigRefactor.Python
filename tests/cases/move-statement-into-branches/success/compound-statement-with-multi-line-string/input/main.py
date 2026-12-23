def report(items, verbose):
    lines = []
    if verbose:
        lines.append("verbose")
    else:
        lines.append("brief")
    for item in items:  # |for
        lines.append("""item:
      %s""" % item)
    return lines


assert report(["a"], True) == ["verbose", "item:\n      a"]
assert report(["b"], False) == ["brief", "item:\n      b"]
