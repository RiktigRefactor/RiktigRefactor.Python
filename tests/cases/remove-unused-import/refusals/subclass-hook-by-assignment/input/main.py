import contextlib
import io

printed = io.StringIO()
with contextlib.redirect_stdout(printed):
    import report
assert printed.getvalue() == "registered Csv\n"
