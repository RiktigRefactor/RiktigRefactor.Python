try:
    from operator import subtract
except ImportError:
    from arithmetic import subtract

assert subtract(5, 3) == 2
