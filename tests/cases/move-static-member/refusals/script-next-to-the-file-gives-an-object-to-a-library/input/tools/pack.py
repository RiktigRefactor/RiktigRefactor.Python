import gzip

import storage

sink = storage.Sink()
with gzip.GzipFile(fileobj=sink, mode="wb", mtime=0) as stream:
    stream.write(b"text")
assert b"out.bin" in b"".join(sink.parts)
