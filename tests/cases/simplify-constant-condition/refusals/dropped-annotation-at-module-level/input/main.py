import settings

assert {"__annotate__", "__annotations__"} & vars(settings).keys()
