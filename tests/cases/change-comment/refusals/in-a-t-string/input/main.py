total = 2
template = t"""{
    total  # two
}"""
assert template.interpolations[0].expression == "\n    total  \n"
