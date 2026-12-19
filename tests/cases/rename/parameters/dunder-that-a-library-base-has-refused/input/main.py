class Words(list):
    def __contains__(self, word):  # |word
        return any(w.lower() == word.lower() for w in self)


assert "A" in Words(["a", "b"])
