import runpy

assert runpy.run_path(".tools/generate.py")["result"] == 2
print("generated")
