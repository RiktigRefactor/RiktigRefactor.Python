import csv
import io
import types


class Semicolons:
    def __init__(self):
        self.delimiter = ";"  # |delimiter


options = types.SimpleNamespace(dialect=Semicolons())
out = io.StringIO()
csv.writer(out, dialect=options.dialect).writerow([1, 2])
assert out.getvalue() == "1;2\r\n"
