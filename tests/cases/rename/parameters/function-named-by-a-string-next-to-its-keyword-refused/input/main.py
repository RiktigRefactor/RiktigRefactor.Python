import io
import logging.config

import lib

out = io.StringIO()
logging.config.dictConfig({
    "version": 1,
    "handlers": {"stream": {"()": "lib.make_handler", "stream": out}},
    "root": {"handlers": ["stream"], "level": "INFO"},
})
logging.info("hello")
assert out.getvalue() == "hello\n"
