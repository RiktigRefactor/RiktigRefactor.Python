import logging.config

import lib

logging.config.dictConfig({
    "version": 1,
    "handlers": {"stream": {"class": "logging.StreamHandler", "stream": "ext://lib.STREAM"}},
    "root": {"handlers": ["stream"], "level": "INFO"},
})
logging.info("hello")
assert lib.STREAM.getvalue() == "hello\n"
