def read_config(path):  # |read_config
    with open(path) as file:
        return file.read()


def load(path):
    return read_config(path)
