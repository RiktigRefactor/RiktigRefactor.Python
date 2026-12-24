def report(items, verbose):
    lines = []
    if verbose:  # |if
        lines.append("verbose")
        for item in items:
            lines.append("""item:
      %s""" % item)
    else:
        lines.append("brief")
        for item in items:
            lines.append("""item:
      %s""" % item)
    return lines


assert report(["a"], True) == ["verbose", "item:\n      a"]
assert report(["b"], False) == ["brief", "item:\n      b"]
