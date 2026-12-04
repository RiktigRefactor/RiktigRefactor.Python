import functools


class Handle:
    def __init__(self, name):
        self.name = name

    def __enter__(self):
        return self

    def __exit__(self, *exception):
        print("exit", self.name)

    def __del__(self):
        print("freed", self.name)


class Holder:
    def __init__(self, name):
        self.first, self.rest = name, []
        self.rest.append(Handle(name))


def closure(name):
    handle = Handle(name)
    return lambda: handle.name


def default(name):
    def give(handle=Handle(name)):
        return handle.name

    return give


def generator(name):
    handle = Handle(name)
    for number in range(2):
        yield handle.name, number


def functions():
    call = closure("closure")
    print(call())
    call = default("default")
    print(call())
    call = None
    print("no call")
    kept = functools.partial(print, Handle("partial"))
    number = 3
    print("functions end", number)


def containers():
    part = slice(Handle("slice"))
    print(part.stop.name)
    part = property(closure("property"))
    error = ValueError(Handle("error"), 1)
    print(error.args[1])
    part = error = None
    print("containers are empty")
    items = [Handle("item")]
    items.append(Holder("holder"))
    print(len(items))
    items = [1]
    print("containers end", items)


def parameter(handle, count=1):
    print(handle.name, count)
    handle = count
    print("parameter", handle)
    count = None
    print("parameter ends")


def managers():
    with Handle("with") as handle:
        print("inside", handle.name)
    handle = None
    print("after with")
    steps = generator("generator")
    print(next(steps))
    steps = None
    print("managers end")


def types():
    element = int
    type Pair = tuple[element, element]

    class Box[T = element]:
        shown = element.__name__

    later = [Pair, Box]
    element = str
    print(later[0].__value__, later[1].shown)
    print(later[1].__type_params__[0].__default__)
    element = None
    return element


def loop():
    last = None
    for number in range(3):
        current = closure(f"loop {number}")
        if number % 2 == 0:
            last = current
        print(number, last())
    print("loop ends")


functions()
containers()
parameter(Handle("argument"), count=2)
managers()
print(types())
loop()
