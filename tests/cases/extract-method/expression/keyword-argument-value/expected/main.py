def extracted(width):
    return width + 1

def render(label, width):
    return "{:>{w}}".format(label, w=extracted(width))


assert render("x", 2) == "  x"
