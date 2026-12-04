import hashlib
import hmac


class T:
    OTHER = 0


class Digest:
    digest_size = 32
    block_size = 32  # |block_size

    def __init__(self, data=b""):
        self.hash = hashlib.sha256(data)

    def update(self, data):
        self.hash.update(data)

    def copy(self):
        copied = Digest()
        copied.hash = self.hash.copy()
        return copied

    def digest(self):
        return self.hash.digest()


def make(data=b""):
    return Digest(data)


signature = hmac.new(b"k" * 40, b"m", digestmod=make).digest()
assert signature.hex().startswith("d662b18213bd")
