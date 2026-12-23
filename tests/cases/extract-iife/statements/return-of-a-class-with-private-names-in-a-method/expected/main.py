class Registry:
    def __init__(self):
        self.__names = []

    def make(self):
        def _extracted1(self):
            class Entry:
                def __init__(self, name):
                    self.__name = name

                def name(self):
                    return self.__name

            self.__names.append(Entry.__name__)
            return Entry
        return _extracted1(self)

    def names(self):
        return self.__names


registry = Registry()
entry = registry.make()("a")
assert entry.name() == "a"
assert vars(entry) == {"_Entry__name": "a"}
assert registry.names() == ["Entry"]
