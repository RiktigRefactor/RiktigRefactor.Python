import os

if os.sep:
    import lib as backend
else:
    import other as backend

print(backend.describe())
