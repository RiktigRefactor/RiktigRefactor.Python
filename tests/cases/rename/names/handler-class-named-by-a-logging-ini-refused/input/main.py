import logging
import logging.config

logging.config.fileConfig("logging.ini")
assert type(logging.getLogger().handlers[0]).__name__ == "MakeHandler"
