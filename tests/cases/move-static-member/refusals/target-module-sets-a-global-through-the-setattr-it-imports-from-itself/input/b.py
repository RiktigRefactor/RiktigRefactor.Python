from b import __setattr__ as set_in_b

set_in_b("m" + "ax", min)


class B:
    k = 1
