import sys

if len(sys.argv) > 5:
    def open(path):  # |open
        return path
print(open.__name__)
assert open.__name__ == 'open'
