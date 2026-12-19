from .text import slug, pad

try:
    from .fast import join_names
except ImportError:
    def join_names(names):
        return "+".join(names)
