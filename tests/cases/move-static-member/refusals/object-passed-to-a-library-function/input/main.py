import csv
import io


class T:
    OTHER = 0


class Semicolons:
    quotechar = '"'
    escapechar = None
    doublequote = True
    skipinitialspace = False
    lineterminator = "\n"
    quoting = 0
    delimiter = ";"  # |delimiter


buffer = io.StringIO()
csv.writer(buffer, dialect=Semicolons()).writerow([1, 2])
assert buffer.getvalue() == "1;2\n"
