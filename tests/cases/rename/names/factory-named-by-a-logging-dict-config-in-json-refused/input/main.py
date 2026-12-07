import json
import logging
import logging.config

with open("logging.json") as config:
    logging.config.dictConfig(json.load(config))
assert isinstance(logging.getLogger().handlers[0], logging.NullHandler)
