import hashlib
import io


class Blob:
    def __init__(self, data):
        self.readable = lambda: True
        self.readinto = io.BytesIO(data).readinto  # |readinto


assert hashlib.file_digest(Blob(b"abc"), "md5").hexdigest() == hashlib.md5(b"abc").hexdigest()
