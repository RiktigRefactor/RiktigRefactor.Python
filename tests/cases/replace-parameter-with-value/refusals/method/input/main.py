class Tagger:
    def tag(self, text, marker):  # |marker
        return marker + text


assert Tagger().tag("a", "*") == "*a"
