def peek():
    namespace = {}
    exec("from prices import *", namespace)
    return namespace.get("net")
