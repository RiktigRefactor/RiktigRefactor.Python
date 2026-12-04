import runpy

from build.user import show

assert show() == 5
assert runpy.run_path("window.pyw")["result"] == 5
print(show())
