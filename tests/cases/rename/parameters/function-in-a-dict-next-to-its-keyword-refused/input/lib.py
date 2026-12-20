import logging


def make_handler(stream):  # |stream
    return logging.StreamHandler(stream)
