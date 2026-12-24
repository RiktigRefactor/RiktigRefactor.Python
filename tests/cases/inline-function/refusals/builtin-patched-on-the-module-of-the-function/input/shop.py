from configfile import read_config


def load(path):
    config = read_config(path)  # |read_config
    return config
