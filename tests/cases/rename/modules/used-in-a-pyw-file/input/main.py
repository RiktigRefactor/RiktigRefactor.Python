import runpy

assert runpy.run_path("window.pyw")["result"] == 2
print("shown")
