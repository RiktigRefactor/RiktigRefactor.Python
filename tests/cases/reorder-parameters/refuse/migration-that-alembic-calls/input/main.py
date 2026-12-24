revision = "1"
down_revision = None


def upgrade(a, b):  # |upgrade
    return a - b


assert upgrade(5, 3) == 2
