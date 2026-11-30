import events


from pricing import total


assert total(1) == 1
assert events.loaded in ([], ["pricing"])
