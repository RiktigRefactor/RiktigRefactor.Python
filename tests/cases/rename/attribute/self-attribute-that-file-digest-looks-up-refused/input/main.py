import hashlib


class Blob:
    def __init__(self, data):
        self.getbuffer = lambda: data  # |getbuffer


assert hashlib.file_digest(Blob(b"abc"), "md5").hexdigest() == hashlib.md5(b"abc").hexdigest()
