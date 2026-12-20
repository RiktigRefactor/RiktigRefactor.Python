def extracted(name):
    text = """Hello,
  {}
end""".format(name)
    upper = text.upper()
    return text, upper

def banner(name):
    text, upper = extracted(name)
    return text, upper


assert banner("x") == ("Hello,\n  x\nend", "HELLO,\n  X\nEND")
