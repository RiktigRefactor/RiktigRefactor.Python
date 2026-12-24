seen = []
def _extracted1():
    seen.append(__name__)
_extracted1()
assert seen == ["__main__"]
